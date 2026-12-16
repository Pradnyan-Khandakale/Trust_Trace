"""Unit and integration tests for TrustTrace Phase 5 application services."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest

from trusttrace.agent.providers.mock import MockProvider
from trusttrace.agent.tools.registry import ToolRegistry
from trusttrace.application import TrustTraceAppContext
from trusttrace.domain.enums import (
    ActionExecutionStatus,
    ActionType,
    ApplicationRole,
    ApprovalStatus,
    ErrorCode,
    InvestigationDisposition,
    InvestigationStatus,
    ReportExportFormat,
    ToolExecutionStatus,
    ToolName,
)
from trusttrace.domain.exceptions import (
    ApprovalError,
    ApprovalRejectedError,
    ApprovalRequiredError,
    AuthorizationError,
    DuplicateActionError,
    EvidenceValidationError,
    InvalidStateTransitionError,
    RecordNotFoundError,
    StateRecoveryError,
    TrustTraceError,
)
from trusttrace.domain.models.approval import ApprovedActionPayload
from trusttrace.domain.models.investigation import ActorContext
from trusttrace.infrastructure.database.initialize import initialize_database
from trusttrace.infrastructure.database.seed import seed_synthetic_data


def _actor(role: ApplicationRole, actor_id: str | None = None) -> ActorContext:
    return ActorContext(
        actor_id=actor_id or f"demo-{role.value.lower()}",
        role=role,
        actor_label=f"Demo {role.value.title()}",
    )


def _setup_seeded_db(db_path: Path) -> Path:
    initialize_database(db_path)
    seed_synthetic_data(db_path=db_path)
    return db_path


def _create_pending_approval_run(
    ctx: TrustTraceAppContext,
    *,
    invoice_id: str = "INV-1047",
    user_request: str = "Investigate INV-1047",
) -> tuple[str, str, str]:
    investigator = _actor(ApplicationRole.INVESTIGATOR)
    execution = ctx.investigation_service.create_investigation(
        investigator,
        invoice_id=invoice_id,
        user_request=user_request,
    )
    paused = ctx.investigation_service.execute_investigation(investigator, execution.run_id)
    assert paused.status == InvestigationStatus.WAITING_FOR_APPROVAL
    pending = ctx.approval_service.get_pending_approvals(
        _actor(ApplicationRole.REVIEWER),
        run_id=paused.run_id,
    )
    assert pending.total_items == 1
    return paused.run_id, paused.case_id, pending.items[0].approval_id


# ---------------------------------------------------------------------------
# InvestigationService tests
# ---------------------------------------------------------------------------


def test_investigation_service_happy_path_and_queries(tmp_path: Path) -> None:
    db_path = _setup_seeded_db(tmp_path / "svc_happy.db")
    investigator = _actor(ApplicationRole.INVESTIGATOR)

    with TrustTraceAppContext(db_path=db_path, provider=MockProvider()) as ctx:
        created = ctx.investigation_service.create_investigation(
            investigator,
            invoice_id="INV-1001",
            user_request="Investigate invoice INV-1001",
            request_id="req-happy-1",
        )
        assert created.status == InvestigationStatus.CREATED

        # Duplicate request_id is rejected rather than creating a duplicate run.
        with pytest.raises(TrustTraceError) as dup_exc:
            ctx.investigation_service.create_investigation(
                investigator,
                invoice_id="INV-1001",
                user_request="Investigate invoice INV-1001",
                request_id="req-happy-1",
            )
        assert dup_exc.value.error_code == ErrorCode.DUPLICATE_REQUEST

        completed = ctx.investigation_service.execute_investigation(investigator, created.run_id)
        assert completed.status == InvestigationStatus.COMPLETED
        assert completed.disposition == InvestigationDisposition.MATCHED
        assert completed.final_report is not None

        status_snapshot = ctx.investigation_service.get_investigation_status(created.run_id)
        assert status_snapshot.status == InvestigationStatus.COMPLETED
        assert status_snapshot.disposition == InvestigationDisposition.MATCHED
        assert status_snapshot.tool_call_count > 0

        evidence_page = ctx.investigation_service.list_evidence(created.run_id)
        assert evidence_page.total_items >= 3
        first_ev = ctx.investigation_service.get_evidence(
            created.run_id,
            evidence_page.items[0].evidence_id,
        )
        assert first_ev.run_id == created.run_id

        events_page = ctx.investigation_service.list_tool_events(created.run_id)
        assert events_page.total_items >= 3

        summary = ctx.investigation_service.get_dashboard_summary()
        assert summary.total_investigations == 1
        assert summary.completed_investigations == 1

        recent = ctx.investigation_service.get_recent_investigations()
        assert recent.total_items == 1

        # Resuming a terminal investigation is blocked.
        with pytest.raises(InvalidStateTransitionError):
            ctx.investigation_service.resume_investigation(investigator, created.run_id)


def test_investigation_service_enforces_single_active_investigation_and_lock_rules(
    tmp_path: Path,
) -> None:
    db_path = _setup_seeded_db(tmp_path / "svc_lock.db")
    investigator = _actor(ApplicationRole.INVESTIGATOR)

    with TrustTraceAppContext(
        db_path=db_path,
        provider=MockProvider(propose_case_note=True),
    ) as ctx:
        run_id, _, _ = _create_pending_approval_run(ctx)

        # Cannot create another run while active_run_lock is held by WAITING_FOR_APPROVAL.
        with pytest.raises(TrustTraceError) as exc_info:
            ctx.investigation_service.create_investigation(
                investigator,
                invoice_id="INV-1001",
                user_request="Investigate INV-1001",
            )
        assert exc_info.value.error_code == ErrorCode.ACTIVE_RUN_EXISTS

        # Cannot resume WAITING_FOR_APPROVAL directly while approval is still PENDING.
        with pytest.raises(ApprovalRequiredError):
            ctx.investigation_service.resume_investigation(investigator, run_id)


def test_investigation_service_handles_graph_failure_and_releases_lock(tmp_path: Path) -> None:
    db_path = _setup_seeded_db(tmp_path / "svc_fail.db")
    investigator = _actor(ApplicationRole.INVESTIGATOR)

    with TrustTraceAppContext(
        db_path=db_path,
        provider=MockProvider(invalid_stage="parse"),
    ) as ctx:
        created = ctx.investigation_service.create_investigation(
            investigator,
            invoice_id="INV-1001",
            user_request="Broken parse output test",
        )
        failed = ctx.investigation_service.execute_investigation(investigator, created.run_id)
        assert failed.status == InvestigationStatus.FAILED
        assert failed.disposition == InvestigationDisposition.INVESTIGATION_FAILED

        # Lock must have been released on terminal FAILED state.
        assert ctx.investigation_repo.get_active_run_lock() is None

        with pytest.raises(InvalidStateTransitionError):
            ctx.investigation_service.resume_investigation(investigator, failed.run_id)


def test_investigation_service_missing_checkpoint_raises_recovery_error(tmp_path: Path) -> None:
    db_path = _setup_seeded_db(tmp_path / "svc_missing_cp.db")
    investigator = _actor(ApplicationRole.INVESTIGATOR)

    with TrustTraceAppContext(
        db_path=db_path,
        provider=MockProvider(propose_case_note=True),
    ) as ctx:
        run_id, _, _ = _create_pending_approval_run(ctx)

    # Reopen with an empty in-memory checkpointer so SQLite has WAITING_FOR_APPROVAL
    # without the checkpoint state for run_id.
    with TrustTraceAppContext(
        db_path=db_path,
        provider=MockProvider(propose_case_note=True),
        in_memory_checkpointer=True,
    ) as ctx_mem:
        reviewer = _actor(ApplicationRole.REVIEWER)
        pending = ctx_mem.approval_service.get_pending_approvals(reviewer, run_id=run_id)
        approval_id = pending.items[0].approval_id
        with pytest.raises(StateRecoveryError):
            ctx_mem.approval_service.approve_case_note(reviewer, approval_id, resume_run=True)


# ---------------------------------------------------------------------------
# ApprovalService RBAC, Hash Binding, Idempotency & Failure Recovery tests
# ---------------------------------------------------------------------------


def test_approval_rbac_blocks_investigator_and_allows_reviewer_and_admin(
    tmp_path: Path,
) -> None:
    db_path = _setup_seeded_db(tmp_path / "svc_rbac.db")
    investigator = _actor(ApplicationRole.INVESTIGATOR)
    reviewer = _actor(ApplicationRole.REVIEWER)
    admin = _actor(ApplicationRole.ADMINISTRATOR)

    with TrustTraceAppContext(
        db_path=db_path,
        provider=MockProvider(propose_case_note=True),
    ) as ctx:
        run_id, case_id, approval_id = _create_pending_approval_run(ctx)

        with pytest.raises(AuthorizationError):
            ctx.approval_service.get_pending_approvals(investigator)
        with pytest.raises(AuthorizationError):
            ctx.approval_service.approve_case_note(investigator, approval_id)
        with pytest.raises(AuthorizationError):
            ctx.approval_service.reject_case_note(investigator, approval_id)
        with pytest.raises(AuthorizationError):
            ctx.approval_service.execute_approved_case_note(investigator, approval_id)

        assert ctx.approval_service.get_case_notes(case_id) == []

        # Administrator can approve & execute cleanly.
        outcome = ctx.approval_service.approve_case_note(
            admin,
            approval_id,
            decision_reason="Admin verified variance.",
            expected_run_id=run_id,
            expected_case_id=case_id,
        )
        assert outcome.approval.approval_status == ApprovalStatus.APPROVED
        assert outcome.approval.execution_status == ActionExecutionStatus.SUCCEEDED
        assert outcome.case_note is not None
        assert outcome.investigation is not None
        assert outcome.investigation.status == InvestigationStatus.COMPLETED
        assert len(ctx.approval_service.get_case_notes(case_id)) == 1
        assert ctx.approval_service.get_pending_approvals(reviewer, run_id=run_id).total_items == 0


def test_approval_rejects_tampered_payload_and_wrong_context(tmp_path: Path) -> None:
    db_path = _setup_seeded_db(tmp_path / "svc_tamper.db")
    reviewer = _actor(ApplicationRole.REVIEWER)

    with TrustTraceAppContext(
        db_path=db_path,
        provider=MockProvider(propose_case_note=True),
    ) as ctx:
        run_id, case_id, approval_id = _create_pending_approval_run(ctx)

        # Wrong run_id or case_id is rejected before any state mutation.
        with pytest.raises(ApprovalError) as wrong_run:
            ctx.approval_service.approve_case_note(
                reviewer,
                approval_id,
                expected_run_id="run_wrong",
            )
        assert wrong_run.value.error_code == ErrorCode.APPROVAL_CONTEXT_MISMATCH

        with pytest.raises(ApprovalError) as wrong_case:
            ctx.approval_service.reject_case_note(
                reviewer,
                approval_id,
                expected_case_id="case_wrong",
            )
        assert wrong_case.value.error_code == ErrorCode.APPROVAL_CONTEXT_MISMATCH

    # Directly tamper action_payload_json in SQLite without updating action_hash.
    with sqlite3.connect(db_path) as raw_conn:
        row = raw_conn.execute(
            "SELECT action_payload_json FROM approvals WHERE approval_id = ?;",
            (approval_id,),
        ).fetchone()
        assert row is not None
        payload_dict = json.loads(row[0])
        payload_dict["note_content"] = "TAMPERED NOTE CONTENT"
        raw_conn.execute(
            "UPDATE approvals SET action_payload_json = ? WHERE approval_id = ?;",
            (json.dumps(payload_dict), approval_id),
        )
        raw_conn.commit()

    with TrustTraceAppContext(
        db_path=db_path,
        provider=MockProvider(propose_case_note=True),
    ) as ctx_after:
        with pytest.raises(ApprovalError) as tampered:
            ctx_after.approval_service.approve_case_note(reviewer, approval_id)
        assert tampered.value.error_code == ErrorCode.APPROVAL_CONTEXT_MISMATCH
        assert ctx_after.approval_service.get_case_notes(case_id) == []


def test_rejected_approval_blocks_execution_and_records_audit(tmp_path: Path) -> None:
    db_path = _setup_seeded_db(tmp_path / "svc_reject.db")
    reviewer = _actor(ApplicationRole.REVIEWER)

    with TrustTraceAppContext(
        db_path=db_path,
        provider=MockProvider(propose_case_note=True),
    ) as ctx:
        run_id, case_id, approval_id = _create_pending_approval_run(ctx)
        outcome = ctx.approval_service.reject_case_note(
            reviewer,
            approval_id,
            decision_reason="Wait for supplier credit memo before posting note.",
        )
        assert outcome.approval.approval_status == ApprovalStatus.REJECTED
        assert outcome.approval.execution_status == ActionExecutionStatus.NOT_EXECUTED
        assert outcome.case_note is None
        assert outcome.investigation is not None
        assert outcome.investigation.status == InvestigationStatus.COMPLETED
        assert ctx.approval_service.get_case_notes(case_id) == []

        with pytest.raises(ApprovalRejectedError):
            ctx.approval_service.execute_approved_case_note(reviewer, approval_id)

        events = ctx.investigation_service.list_tool_events(run_id, page_size=50).items
        assert any(
            ev.tool_name == ToolName.CREATE_CASE_NOTE
            and ev.status == ToolExecutionStatus.REJECTED
            for ev in events
        )


def test_duplicate_execution_and_simulated_failure_preserve_status_independence(
    tmp_path: Path,
) -> None:
    db_path = _setup_seeded_db(tmp_path / "svc_exec_states.db")
    reviewer = _actor(ApplicationRole.REVIEWER)

    with TrustTraceAppContext(
        db_path=db_path,
        provider=MockProvider(propose_case_note=True),
    ) as ctx:
        run_id, case_id, approval_id = _create_pending_approval_run(ctx)

        # Simulate write failure after APPROVED decision.
        failed_outcome = ctx.approval_service.approve_case_note(
            reviewer,
            approval_id,
            decision_reason="Approved but DB write simulated failure.",
            simulate_write_failure=True,
            resume_run=True,
        )
        assert failed_outcome.approval.approval_status == ApprovalStatus.APPROVED
        assert failed_outcome.approval.execution_status == ActionExecutionStatus.FAILED
        assert failed_outcome.case_note is None
        assert ctx.approval_service.get_case_notes(case_id) == []
        assert failed_outcome.investigation is not None
        assert failed_outcome.investigation.status == InvestigationStatus.FAILED

        # Re-executing a FAILED execution without reconciliation must fail safely.
        with pytest.raises(ApprovalError) as retry_err:
            ctx.approval_service.execute_approved_case_note(reviewer, approval_id)
        assert retry_err.value.error_code == ErrorCode.INVALID_RUN_STATE

        report = ctx.report_service.get_investigation_report(run_id)
        assert any("APPROVED" in lim and "FAILED" in lim for lim in report.limitations)


def test_duplicate_execution_raises_duplicate_action_error_and_blocks_direct_tool_write(
    tmp_path: Path,
) -> None:
    db_path = _setup_seeded_db(tmp_path / "svc_dup.db")
    reviewer = _actor(ApplicationRole.REVIEWER)

    with TrustTraceAppContext(
        db_path=db_path,
        provider=MockProvider(propose_case_note=True),
    ) as ctx:
        run_id, case_id, approval_id = _create_pending_approval_run(ctx)

        # Direct model tool execution must remain blocked.
        registry = ToolRegistry(
            invoice_repo=ctx.invoice_repo,
            po_repo=ctx.po_repo,
            vendor_repo=ctx.vendor_repo,
            policy_repo=ctx.policy_repo,
            audit_repo=ctx.audit_repo,
            evidence_repo=ctx.evidence_repo,
        )
        blocked = registry.execute_tool(
            ToolName.CREATE_CASE_NOTE,
            {
                "case_id": case_id,
                "run_id": run_id,
                "note_content": "Bypass attempt",
            },
            run_id=run_id,
            case_id=case_id,
            related_step="STEP-BYPASS",
            current_tool_call_count=0,
            next_sequence_no=99,
        )
        assert blocked.tool_output.success is False
        assert blocked.tool_output.error_code == ErrorCode.APPROVAL_REQUIRED

        # Normal approval + execution succeeds once.
        outcome = ctx.approval_service.approve_case_note(reviewer, approval_id)
        assert outcome.approval.execution_status == ActionExecutionStatus.SUCCEEDED
        assert len(ctx.approval_service.get_case_notes(case_id)) == 1

        # Re-running execute_approved_case_note raises DuplicateActionError.
        with pytest.raises(DuplicateActionError):
            ctx.approval_service.execute_approved_case_note(reviewer, approval_id)
        # Re-submitting approve_case_note on an already-decided approval is also rejected safely.
        with pytest.raises((InvalidStateTransitionError, DuplicateActionError)):
            ctx.approval_service.approve_case_note(reviewer, approval_id)
        assert len(ctx.approval_service.get_case_notes(case_id)) == 1


# ---------------------------------------------------------------------------
# ReportService tests
# ---------------------------------------------------------------------------


def test_report_service_validation_export_and_immutability(tmp_path: Path) -> None:
    db_path = _setup_seeded_db(tmp_path / "svc_report.db")
    investigator = _actor(ApplicationRole.INVESTIGATOR)
    reviewer = _actor(ApplicationRole.REVIEWER)

    with TrustTraceAppContext(
        db_path=db_path,
        provider=MockProvider(propose_case_note=True),
    ) as ctx:
        with pytest.raises(RecordNotFoundError):
            ctx.report_service.get_investigation_report("run_missing")

        run_id, _, approval_id = _create_pending_approval_run(ctx)
        # WAITING_FOR_APPROVAL cannot return a final report yet.
        with pytest.raises(InvalidStateTransitionError):
            ctx.report_service.get_investigation_report(run_id)

        ctx.approval_service.approve_case_note(
            reviewer,
            approval_id,
            decision_reason="Confirmed variance note.",
        )

        report_first = ctx.report_service.get_investigation_report(run_id)
        report_second = ctx.report_service.get_investigation_report(run_id)
        assert report_first == report_second
        assert any(
            "Approved case note" in lim and approval_id in lim
            for lim in report_first.limitations
        )

        json_text = ctx.report_service.export_investigation_report(run_id, ReportExportFormat.JSON)
        parsed = json.loads(json_text)
        assert parsed["run_id"] == run_id
        assert parsed["disposition"] == "DISCREPANCY_FOUND"
        assert any(approval_id in lim for lim in parsed["limitations"])

        md_text = ctx.report_service.export_investigation_report(
            run_id,
            ReportExportFormat.MARKDOWN,
        )
        assert run_id in md_text
        assert "INV-1047" in md_text

    # Corrupt persisted report ownership in SQLite and verify ReportService catches it.
    with sqlite3.connect(db_path) as raw_conn:
        row = raw_conn.execute(
            "SELECT final_report_json FROM investigations WHERE run_id = ?;",
            (run_id,),
        ).fetchone()
        assert row is not None
        report_dict = json.loads(row[0])
        report_dict["run_id"] = "run_forged"
        raw_conn.execute(
            "UPDATE investigations SET final_report_json = ? WHERE run_id = ?;",
            (json.dumps(report_dict), run_id),
        )
        raw_conn.commit()

    with TrustTraceAppContext(db_path=db_path, provider=MockProvider()) as ctx_corrupt:
        with pytest.raises(EvidenceValidationError):
            ctx_corrupt.report_service.get_investigation_report(run_id)
        assert investigator.role == ApplicationRole.INVESTIGATOR
