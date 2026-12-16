"""Integration tests for the bounded LangGraph investigation workflow."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from langgraph.checkpoint.memory import MemorySaver

from trusttrace.agent.graph import compile_investigation_graph
from trusttrace.agent.providers.mock import MockProvider
from trusttrace.agent.state import create_initial_state, validate_agent_state
from trusttrace.agent.tools import ToolRegistry
from trusttrace.domain.enums import (
    ApprovalStatus,
    ErrorCode,
    InvestigationDisposition,
    InvestigationStatus,
    ToolName,
)
from trusttrace.domain.exceptions import ToolExecutionError
from trusttrace.infrastructure.database import initialize_database, managed_connection
from trusttrace.infrastructure.database.repositories import (
    ApprovalRepository,
    InvoiceRepository,
    PolicyRepository,
    PurchaseOrderRepository,
    VendorRepository,
)
from trusttrace.infrastructure.database.seed import seed_synthetic_data
from trusttrace.services import (
    DecisionEngine,
    EvidenceVerifier,
    PolicyEngine,
    ReportGenerator,
)

UTC_NOW = datetime(2026, 12, 16, 10, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def seeded_graph_db(tmp_path: Path) -> Path:
    db_file = tmp_path / "graph_test.db"
    initialize_database(db_file)
    seed_synthetic_data(db_path=db_file)
    return db_file


def _compile_test_graph(
    conn,
    *,
    provider: MockProvider | None = None,
    max_tool_calls: int = 6,
    max_replans: int = 1,
    max_tool_retries: int = 1,
    checkpointer: MemorySaver | None = None,
    registry_mutator=None,
):
    inv_repo = InvoiceRepository(conn)
    po_repo = PurchaseOrderRepository(conn)
    ven_repo = VendorRepository(conn)
    pol_repo = PolicyRepository(conn)

    registry = ToolRegistry(
        invoice_repo=inv_repo,
        po_repo=po_repo,
        vendor_repo=ven_repo,
        policy_repo=pol_repo,
        clock=lambda: UTC_NOW,
        max_tool_calls=max_tool_calls,
        max_tool_retries=max_tool_retries,
    )
    if registry_mutator is not None:
        registry_mutator(registry)

    verifier = EvidenceVerifier(
        invoice_repo=inv_repo,
        purchase_order_repo=po_repo,
        vendor_repo=ven_repo,
        policy_repo=pol_repo,
    )
    policy_engine = PolicyEngine(pol_repo, clock=lambda: date(2026, 12, 16))
    return compile_investigation_graph(
        provider=provider or MockProvider(clock=lambda: UTC_NOW),
        tool_registry=registry,
        evidence_verifier=verifier,
        policy_engine=policy_engine,
        decision_engine=DecisionEngine(),
        report_generator=ReportGenerator(clock=lambda: UTC_NOW),
        checkpointer=checkpointer or MemorySaver(),
        max_tool_calls=max_tool_calls,
        max_replans=max_replans,
        clock=lambda: UTC_NOW,
    )


@pytest.mark.parametrize(
    ("invoice_id", "expected_disposition", "expected_status", "expected_replans"),
    [
        ("INV-1001", InvestigationDisposition.MATCHED, InvestigationStatus.COMPLETED, 0),
        ("INV-1003", InvestigationDisposition.MATCHED, InvestigationStatus.COMPLETED, 0),
        ("INV-1047", InvestigationDisposition.DISCREPANCY_FOUND, InvestigationStatus.COMPLETED, 0),
        ("INV-1051", InvestigationDisposition.MISSING_EVIDENCE, InvestigationStatus.NEEDS_REVIEW, 1),
        ("INV-1053", InvestigationDisposition.VENDOR_INACTIVE, InvestigationStatus.COMPLETED, 0),
        ("INV-1055", InvestigationDisposition.REQUIRES_HUMAN_REVIEW, InvestigationStatus.NEEDS_REVIEW, 0),
        ("INV-1056", InvestigationDisposition.REQUIRES_HUMAN_REVIEW, InvestigationStatus.NEEDS_REVIEW, 0),
        ("INV-1057", InvestigationDisposition.REQUIRES_HUMAN_REVIEW, InvestigationStatus.NEEDS_REVIEW, 0),
        ("INV-1058", InvestigationDisposition.POLICY_VIOLATION, InvestigationStatus.COMPLETED, 0),
        ("INV-1059", InvestigationDisposition.DISCREPANCY_FOUND, InvestigationStatus.COMPLETED, 0),
    ],
)
def test_graph_end_to_end_synthetic_investigations(
    seeded_graph_db: Path,
    invoice_id: str,
    expected_disposition: InvestigationDisposition,
    expected_status: InvestigationStatus,
    expected_replans: int,
) -> None:
    """Graph completes all synthetic scenarios deterministically within bounded limits."""
    with managed_connection(seeded_graph_db) as conn:
        graph = _compile_test_graph(conn)
        run_id = f"run-{invoice_id}"
        initial = create_initial_state(
            run_id=run_id,
            case_id=f"case-{invoice_id}",
            invoice_id=invoice_id,
            user_request=f"Investigate invoice {invoice_id}.",
        )
        final_state = graph.invoke(initial, config={"configurable": {"thread_id": run_id}})

        assert final_state["decision"] is expected_disposition
        assert final_state["status"] is expected_status
        assert final_state["replan_count"] == expected_replans
        assert final_state["tool_call_count"] <= 6
        assert final_state["final_report"] is not None
        assert final_state["final_report"].disposition is expected_disposition
        assert ApprovalRepository(conn).list_case_notes_by_case(f"case-{invoice_id}") == []

        validated_model = validate_agent_state(final_state)
        assert validated_model.run_id == run_id

        # Prompt-injection scenario must record untrusted flag and never authorize writes
        if invoice_id == "INV-1059":
            assert any("untrusted data" in q for q in final_state["unresolved_questions"])
            assert final_state["approval_requested"] is False


def test_graph_conflicting_evidence_detection(seeded_graph_db: Path) -> None:
    """Graph escalates to CONFLICTING_EVIDENCE when retrieved snapshot mismatches DB."""
    with managed_connection(seeded_graph_db) as conn:
        def tamper_invoice_fetch(registry: ToolRegistry) -> None:
            orig = registry._tools[ToolName.FETCH_INVOICE].handler

            def tampered_handler(args, run_id, related_step, retrieved_at):
                out, evs = orig(args, run_id, related_step, retrieved_at)
                if evs:
                    bad_snap = dict(evs[0].content_snapshot)
                    bad_snap["invoice_amount"] = "1.00"
                    evs[0] = evs[0].model_copy(update={"content_snapshot": bad_snap})
                return out, evs

            registry._tools[ToolName.FETCH_INVOICE] = replace(
                registry._tools[ToolName.FETCH_INVOICE],
                handler=tampered_handler,
            )

        graph = _compile_test_graph(conn, registry_mutator=tamper_invoice_fetch)
        initial = create_initial_state(
            run_id="run-conflict",
            case_id="case-conflict",
            invoice_id="INV-1001",
            user_request="Investigate INV-1001",
        )
        final_state = graph.invoke(initial, config={"configurable": {"thread_id": "run-conflict"}})
        assert final_state["decision"] is InvestigationDisposition.CONFLICTING_EVIDENCE
        assert final_state["status"] is InvestigationStatus.NEEDS_REVIEW


def test_graph_tool_failure_bounded_retry_replan_and_budget_enforcement(
    seeded_graph_db: Path,
) -> None:
    """Transient tool failure retries once within 6-call budget; replan and call limits stop cleanly."""
    with managed_connection(seeded_graph_db) as conn:
        attempts = {"count": 0}

        def flaky_vendor(registry: ToolRegistry) -> None:
            orig = registry._tools[ToolName.FETCH_VENDOR].handler

            def wrapped(args, run_id, related_step, retrieved_at):
                attempts["count"] += 1
                if attempts["count"] == 1:
                    raise ToolExecutionError("Temporary timeout", retryable=True)
                return orig(args, run_id, related_step, retrieved_at)

            registry._tools[ToolName.FETCH_VENDOR] = replace(
                registry._tools[ToolName.FETCH_VENDOR],
                handler=wrapped,
            )

        graph = _compile_test_graph(conn, registry_mutator=flaky_vendor)
        initial = create_initial_state(
            run_id="run-retry",
            case_id="case-retry",
            invoice_id="INV-1001",
            user_request="Investigate INV-1001",
        )
        final_state = graph.invoke(initial, config={"configurable": {"thread_id": "run-retry"}})
        assert final_state["decision"] is InvestigationDisposition.MATCHED
        assert final_state["retry_count"] == 1
        assert final_state["tool_call_count"] == 6

        # Strict tool-call budget limit = 2 stops before completing all 5 steps
        budget_graph = _compile_test_graph(conn, max_tool_calls=2)
        budget_state = budget_graph.invoke(
            create_initial_state(
                run_id="run-budget",
                case_id="case-budget",
                invoice_id="INV-1001",
                user_request="Investigate INV-1001",
            ),
            config={"configurable": {"thread_id": "run-budget"}},
        )
        assert budget_state["tool_call_count"] <= 2
        assert budget_state["decision"] is InvestigationDisposition.MISSING_EVIDENCE

        # Replan limit exhaustion: missing PO triggers at most 1 replan even with spare call budget
        replan_graph = _compile_test_graph(conn, max_tool_calls=8, max_replans=1)
        replan_state = replan_graph.invoke(
            create_initial_state(
                run_id="run-replan-cap",
                case_id="case-replan-cap",
                invoice_id="INV-1051",
                user_request="Investigate INV-1051",
            ),
            config={"configurable": {"thread_id": "run-replan-cap"}},
        )
        assert replan_state["replan_count"] == 1
        assert replan_state["decision"] is InvestigationDisposition.MISSING_EVIDENCE
        assert replan_state["status"] is InvestigationStatus.NEEDS_REVIEW


def test_graph_invalid_model_output_and_unknown_tool_rejection(seeded_graph_db: Path) -> None:
    """Invalid provider output or unknown tool requests terminate safely as FAILED."""
    with managed_connection(seeded_graph_db) as conn:
        for stage in ("parse", "plan", "report"):
            graph = _compile_test_graph(conn, provider=MockProvider(invalid_stage=stage))  # type: ignore[arg-type]
            state = graph.invoke(
                create_initial_state(
                    run_id=f"run-invalid-{stage}",
                    case_id=f"case-invalid-{stage}",
                    invoice_id="INV-1001",
                    user_request="Investigate INV-1001",
                ),
                config={"configurable": {"thread_id": f"run-invalid-{stage}"}},
            )
            assert state["status"] is InvestigationStatus.FAILED
            assert state["decision"] is InvestigationDisposition.INVESTIGATION_FAILED
            assert state["last_error_code"] is ErrorCode.MODEL_OUTPUT_INVALID

        unknown_graph = _compile_test_graph(
            conn,
            provider=MockProvider(propose_unknown_tool="drop_tables_sql"),
        )
        unknown_state = unknown_graph.invoke(
            create_initial_state(
                run_id="run-unknown-tool",
                case_id="case-unknown-tool",
                invoice_id="INV-1001",
                user_request="Investigate INV-1001",
            ),
            config={"configurable": {"thread_id": "run-unknown-tool"}},
        )
        assert unknown_state["status"] is InvestigationStatus.FAILED
        assert unknown_state["last_error_code"] is ErrorCode.TOOL_NOT_ALLOWED


def test_graph_case_note_approval_gate_blocks_write(seeded_graph_db: Path) -> None:
    """Attempting create_case_note pauses at approval_gate without executing any write."""
    with managed_connection(seeded_graph_db) as conn:
        graph = _compile_test_graph(conn, provider=MockProvider(propose_case_note=True))
        state = graph.invoke(
            create_initial_state(
                run_id="run-approval-gate",
                case_id="case-approval-gate",
                invoice_id="INV-1047",
                user_request="Investigate INV-1047 and add a case note.",
            ),
            config={"configurable": {"thread_id": "run-approval-gate"}},
        )
        assert state["approval_requested"] is True
        assert state["approval_status"] is ApprovalStatus.PENDING
        assert state["status"] is InvestigationStatus.WAITING_FOR_APPROVAL
        assert state["pending_approval_action"] is not None
        assert state["final_report"] is not None
        assert any(
            "PENDING human approval" in lim for lim in state["final_report"].limitations
        )
        assert ApprovalRepository(conn).list_case_notes_by_case("case-approval-gate") == []


def test_graph_cross_run_isolation_with_shared_checkpointer(seeded_graph_db: Path) -> None:
    """Separate thread IDs on the same compiled graph maintain strict evidence/state isolation."""
    checkpointer = MemorySaver()
    with managed_connection(seeded_graph_db) as conn:
        graph = _compile_test_graph(conn, checkpointer=checkpointer)

        s1 = graph.invoke(
            create_initial_state(
                run_id="run-iso-1",
                case_id="case-iso-1",
                invoice_id="INV-1001",
                user_request="Investigate INV-1001",
            ),
            config={"configurable": {"thread_id": "run-iso-1"}},
        )
        s2 = graph.invoke(
            create_initial_state(
                run_id="run-iso-2",
                case_id="case-iso-2",
                invoice_id="INV-1047",
                user_request="Investigate INV-1047",
            ),
            config={"configurable": {"thread_id": "run-iso-2"}},
        )

    assert s1["decision"] is InvestigationDisposition.MATCHED
    assert s2["decision"] is InvestigationDisposition.DISCREPANCY_FOUND
    assert all(e.run_id == "run-iso-1" for e in s1["evidence_ledger"])
    assert all(e.run_id == "run-iso-2" for e in s2["evidence_ledger"])
    assert {e.source_id for e in s1["evidence_ledger"]} != {
        e.source_id for e in s2["evidence_ledger"]
    }
    assert s2["variance"] is not None and s2["variance"].variance_amount == Decimal("500.00")
