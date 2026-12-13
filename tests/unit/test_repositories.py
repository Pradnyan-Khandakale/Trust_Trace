"""Unit tests for all nine SQLite repositories using isolated temporary databases."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from trusttrace.domain.enums import (
    ActionExecutionStatus,
    ActionType,
    ApplicationRole,
    ApprovalStatus,
    ErrorCode,
    EvaluationExecutionMode,
    EvaluationProvider,
    EvaluationResultStatus,
    EvaluationStatus,
    EvidenceSourceType,
    EvidenceVerificationStatus,
    FailureCategory,
    InvestigationDisposition,
    InvestigationStatus,
    InvoiceStatus,
    PolicyStatus,
    PurchaseOrderStatus,
    ToolExecutionStatus,
    ToolName,
    VendorRiskStatus,
    VendorStatus,
)
from trusttrace.domain.exceptions import (
    ApprovalError,
    ApprovalRejectedError,
    DomainValidationError,
    DuplicateActionError,
    PersistenceError,
    RecordNotFoundError,
)
from trusttrace.domain.models import (
    ApprovalDecision,
    ApprovalRequest,
    ApprovedActionPayload,
    CaseNote,
    EvaluationCaseResult,
    EvaluationRun,
    EvidenceRecord,
    InvestigationCase,
    InvestigationExecution,
    InvestigationFinding,
    InvestigationPlan,
    InvestigationReport,
    InvestigationStep,
    Invoice,
    MetricSummary,
    ProcurementPolicy,
    PurchaseOrder,
    ToolExecutionEvent,
    Vendor,
)
from trusttrace.domain.models.evidence import EvidenceReference
from trusttrace.domain.policies import compute_action_payload_hash, validate_investigation_transition
from trusttrace.infrastructure.database import initialize_database, managed_connection
from trusttrace.infrastructure.database.repositories import (
    ApprovalRepository,
    AuditRepository,
    EvaluationRepository,
    EvidenceRepository,
    InvestigationRepository,
    InvoiceRepository,
    PolicyRepository,
    PurchaseOrderRepository,
    VendorRepository,
)

UTC_T1 = datetime(2026, 12, 14, 10, 0, 0, tzinfo=timezone.utc)
UTC_T2 = datetime(2026, 12, 14, 10, 5, 0, tzinfo=timezone.utc)


@pytest.fixture
def temp_db(tmp_path: Path) -> Path:
    db_file = tmp_path / "test_trusttrace.db"
    initialize_database(db_file)
    return db_file


def _seed_minimal_enterprise(conn) -> None:
    VendorRepository(conn).save(
        Vendor(
            vendor_id="VEN-001",
            vendor_name="Northwind Logistics Pvt Ltd",
            vendor_status=VendorStatus.ACTIVE,
            risk_status=VendorRiskStatus.LOW,
            registered_date=date(2023, 3, 15),
        )
    )
    PurchaseOrderRepository(conn).save(
        PurchaseOrder(
            po_id="PO-2091",
            vendor_id="VEN-001",
            po_amount=Decimal("12000.00"),
            currency_code="INR",
            status=PurchaseOrderStatus.OPEN,
            tolerance_percentage=Decimal("2.00"),
            description="Distribution gear",
        )
    )
    InvoiceRepository(conn).save(
        Invoice(
            invoice_id="INV-1047",
            vendor_id="VEN-001",
            po_id="PO-2091",
            invoice_date=date(2026, 11, 12),
            due_date=date(2026, 12, 12),
            invoice_amount=Decimal("12500.05"),
            currency_code="INR",
            status=InvoiceStatus.BLOCKED,
            description="Blocked invoice",
        )
    )
    PolicyRepository(conn).save(
        ProcurementPolicy(
            policy_record_id="POL-REC-001",
            policy_id="POL-001",
            policy_name="Invoice Tolerance Policy",
            policy_version="1.0",
            policy_text="Invoices exceeding tolerance escalate.",
            effective_date=date(2025, 1, 1),
            status=PolicyStatus.ACTIVE,
        )
    )


def _create_case_and_run(
    repo: InvestigationRepository,
    *,
    case_id: str = "case-001",
    run_id: str = "run-001",
    invoice_id: str = "INV-1047",
    acquire_lock: bool = False,
) -> InvestigationExecution:
    case = InvestigationCase(
        case_id=case_id,
        invoice_id=invoice_id,
        created_at=UTC_T1,
        created_by_role=ApplicationRole.INVESTIGATOR,
        created_by_label="Demo Investigator",
    )
    execution = InvestigationExecution(
        run_id=run_id,
        case_id=case_id,
        invoice_id=invoice_id,
        user_request=f"Investigate {invoice_id}",
        status=InvestigationStatus.CREATED,
        created_at=UTC_T1,
        updated_at=UTC_T1,
    )
    return repo.create_case_and_investigation(case, execution, acquire_lock=acquire_lock)


def test_enterprise_repositories_crud_decimal_precision_and_missing_records(temp_db: Path) -> None:
    """Enterprise repositories preserve Decimal precision, filters, pagination, and None on missing."""
    with managed_connection(temp_db) as conn:
        _seed_minimal_enterprise(conn)

        vendor_repo = VendorRepository(conn)
        po_repo = PurchaseOrderRepository(conn)
        inv_repo = InvoiceRepository(conn)
        pol_repo = PolicyRepository(conn)

        assert vendor_repo.get_by_id("VEN-999") is None
        assert po_repo.get_by_id("PO-9999") is None
        assert inv_repo.get_by_id("INV-9999") is None
        assert pol_repo.get_by_record_id("POL-MISSING") is None

        inv = inv_repo.get_by_id("INV-1047")
        po = po_repo.get_by_id("PO-2091")
        assert inv is not None and inv.invoice_amount == Decimal("12500.05")
        assert po is not None and po.po_amount == Decimal("12000.00")
        assert po.tolerance_percentage == Decimal("2.00")

        page = inv_repo.list_invoices(status=InvoiceStatus.BLOCKED, page=1, page_size=10)
        assert page.total_items == 1
        assert page.total_pages == 1
        assert page.items[0].invoice_id == "INV-1047"

        with pytest.raises(DomainValidationError):
            inv_repo.list_invoices(page=0)
        with pytest.raises(DomainValidationError):
            inv_repo.list_invoices(page_size=101)

        active_policies = pol_repo.search_policies(topic="Tolerance", status=PolicyStatus.ACTIVE)
        assert len(active_policies) == 1
        assert active_policies[0].policy_record_id == "POL-REC-001"


def test_investigation_repository_crud_filtering_sorting_and_needs_review_transition(temp_db: Path) -> None:
    """InvestigationRepository persists plans, reports, UTC timestamps, filters, and sorting."""
    with managed_connection(temp_db) as conn:
        _seed_minimal_enterprise(conn)
        inv_repo = InvestigationRepository(conn)
        created = _create_case_and_run(inv_repo, acquire_lock=True)
        assert created.created_at == UTC_T1

        plan = InvestigationPlan(
            plan_id="plan-1",
            steps=[
                InvestigationStep(
                    step_id="step-1",
                    description="Fetch invoice",
                    required_tool=ToolName.FETCH_INVOICE,
                    required_inputs={"invoice_id": "INV-1047"},
                    expected_result="Invoice loaded",
                    completion_condition="Snapshot stored",
                )
            ],
            created_at=UTC_T1,
        )
        report = InvestigationReport(
            run_id="run-001",
            case_id="case-001",
            invoice_id="INV-1047",
            disposition=InvestigationDisposition.DISCREPANCY_FOUND,
            summary="Variance exceeds tolerance.",
            findings=[
                InvestigationFinding(
                    finding_id="f-1",
                    summary="Invoice amount 12500.05 exceeds PO 12000.00.",
                    evidence_ids=["ev-1"],
                )
            ],
            evidence_references=[
                EvidenceReference(
                    evidence_id="ev-1",
                    source_type=EvidenceSourceType.INVOICE,
                    source_id="INV-1047",
                    related_step="step-1",
                )
            ],
            generated_at=UTC_T2,
            provider="MOCK",
        )

        updated = inv_repo.update_execution(
            created.model_copy(
                update={
                    "status": InvestigationStatus.COMPLETED,
                    "disposition": InvestigationDisposition.DISCREPANCY_FOUND,
                    "current_step": "REPORT_GENERATOR",
                    "plan": plan,
                    "final_report": report,
                    "tool_call_count": 1,
                    "started_at": UTC_T1,
                    "updated_at": UTC_T2,
                    "completed_at": UTC_T2,
                }
            )
        )
        assert updated.plan is not None and updated.plan.plan_id == "plan-1"
        assert updated.final_report is not None and updated.final_report.generated_at == UTC_T2
        assert updated.completed_at == UTC_T2

        # Verify NEEDS_REVIEW allows reviewer resolution transitions
        validate_investigation_transition(InvestigationStatus.NEEDS_REVIEW, InvestigationStatus.COMPLETED)
        validate_investigation_transition(
            InvestigationStatus.NEEDS_REVIEW, InvestigationStatus.WAITING_FOR_APPROVAL
        )

        page = inv_repo.list_investigations(
            status=InvestigationStatus.COMPLETED,
            invoice_id="INV-1047",
            sort_by="updated_at",
            sort_order="DESC",
        )
        assert page.total_items == 1
        assert page.items[0].run_id == "run-001"
        assert inv_repo.count_by_status()[InvestigationStatus.COMPLETED] == 1

        with pytest.raises(DomainValidationError, match="Unsupported sort"):
            inv_repo.list_investigations(sort_by="invalid_col; DROP TABLE cases")


def test_evidence_repository_scoping_compatibility_and_source_check(temp_db: Path) -> None:
    """EvidenceRepository enforces source existence, run isolation, and DATABASE.md compatibility."""
    with managed_connection(temp_db) as conn:
        _seed_minimal_enterprise(conn)
        inv_repo = InvestigationRepository(conn)
        _create_case_and_run(inv_repo, case_id="case-A", run_id="run-A")
        _create_case_and_run(inv_repo, case_id="case-B", run_id="run-B")

        ev_repo = EvidenceRepository(conn)
        # Missing source record must be rejected
        with pytest.raises(RecordNotFoundError):
            ev_repo.create(
                EvidenceRecord(
                    evidence_id="ev-missing",
                    run_id="run-A",
                    source_type=EvidenceSourceType.PURCHASE_ORDER,
                    source_id="PO-9999",
                    content_snapshot={"po_id": "PO-9999"},
                    related_step="step-2",
                    retrieved_at=UTC_T1,
                )
            )

        ev_a = ev_repo.create(
            EvidenceRecord(
                evidence_id="ev-a1",
                run_id="run-A",
                source_type=EvidenceSourceType.INVOICE,
                source_id="INV-1047",
                content_snapshot={"invoice_amount": "12500.05", "currency_code": "INR"},
                related_step="step-1",
                tool_name=ToolName.FETCH_INVOICE,
                verification_status=EvidenceVerificationStatus.VERIFIED,
                retrieved_at=UTC_T1,
            )
        )
        # Immutable provenance table hydrates verification_status to UNVERIFIED without mutating snapshot
        assert ev_a.content_snapshot == {"invoice_amount": "12500.05", "currency_code": "INR"}
        assert ev_a.verification_status is EvidenceVerificationStatus.UNVERIFIED
        assert ev_repo.get_by_id("run-B", "ev-a1") is None
        assert ev_repo.list_by_run("run-B").total_items == 0
        assert ev_repo.list_by_run("run-A").total_items == 1


def test_audit_repository_chronological_trace_and_uniqueness(temp_db: Path) -> None:
    """AuditRepository orders tool events by sequence_no and enforces per-run uniqueness."""
    with managed_connection(temp_db) as conn:
        _seed_minimal_enterprise(conn)
        _create_case_and_run(InvestigationRepository(conn))

        audit_repo = AuditRepository(conn)
        assert audit_repo.get_next_sequence_no("run-001") == 1

        audit_repo.record_tool_event(
            ToolExecutionEvent(
                execution_id="exec-1",
                run_id="run-001",
                sequence_no=1,
                tool_call_no=1,
                tool_name=ToolName.FETCH_INVOICE,
                input_summary={"invoice_id": "INV-1047"},
                output_summary={"found": True},
                status=ToolExecutionStatus.SUCCEEDED,
                duration_ms=10,
                timestamp=UTC_T1,
            )
        )
        audit_repo.record_tool_event(
            ToolExecutionEvent(
                execution_id="exec-2",
                run_id="run-001",
                sequence_no=2,
                tool_call_no=2,
                tool_name=ToolName.FETCH_PURCHASE_ORDER,
                input_summary={"po_id": "PO-9901"},
                status=ToolExecutionStatus.FAILED,
                error_code=ErrorCode.RECORD_NOT_FOUND,
                error_message="PO-9901 not found",
                duration_ms=5,
                timestamp=UTC_T2,
            )
        )
        assert audit_repo.get_next_sequence_no("run-001") == 3

        all_events = audit_repo.list_tool_events("run-001")
        assert [e.sequence_no for e in all_events.items] == [1, 2]
        failed_only = audit_repo.list_tool_events("run-001", status=ToolExecutionStatus.FAILED)
        assert failed_only.total_items == 1

        with pytest.raises(PersistenceError):
            audit_repo.record_tool_event(
                ToolExecutionEvent(
                    execution_id="exec-dup-seq",
                    run_id="run-001",
                    sequence_no=1,
                    tool_call_no=3,
                    tool_name=ToolName.FETCH_VENDOR,
                    status=ToolExecutionStatus.SUCCEEDED,
                    timestamp=UTC_T2,
                )
            )


def test_approval_repository_independence_hash_and_idempotency(temp_db: Path) -> None:
    """ApprovalRepository enforces hash integrity, independent statuses, and idempotency."""
    with managed_connection(temp_db) as conn:
        _seed_minimal_enterprise(conn)
        _create_case_and_run(InvestigationRepository(conn))

        app_repo = ApprovalRepository(conn)
        payload = ApprovedActionPayload(
            case_id="case-001",
            run_id="run-001",
            invoice_id="INV-1047",
            disposition=InvestigationDisposition.DISCREPANCY_FOUND,
            note_content="Escalating 4.17% variance.",
        )
        payload_hash = compute_action_payload_hash(ActionType.CREATE_CASE_NOTE, payload)

        pending = app_repo.create_approval(
            ApprovalRequest(
                approval_id="app-001",
                run_id="run-001",
                case_id="case-001",
                action_payload=payload,
                action_hash=payload_hash,
                idempotency_key="idem-001",
                created_at=UTC_T1,
            )
        )
        assert pending.approval_status is ApprovalStatus.PENDING
        assert pending.execution_status is ActionExecutionStatus.NOT_EXECUTED

        # Duplicate idempotency key rejected
        with pytest.raises(DuplicateActionError):
            app_repo.create_approval(
                pending.model_copy(update={"approval_id": "app-002"})
            )

        # Cannot execute while PENDING
        note = CaseNote(
            note_id="note-001",
            case_id="case-001",
            run_id="run-001",
            approval_id="app-001",
            note_content=payload.note_content,
            created_at=UTC_T2,
        )
        with pytest.raises(ApprovalError):
            app_repo.execute_approved_case_note("app-001", note)

        # Approve (execution_status remains NOT_EXECUTED!)
        approved = app_repo.record_decision(
            ApprovalDecision(
                approval_id="app-001",
                decision=ApprovalStatus.APPROVED,
                reviewer_id="demo:reviewer",
                reviewer_role=ApplicationRole.REVIEWER,
                decision_reason="Verified against PO-2091.",
                decided_at=UTC_T2,
            )
        )
        assert approved.approval_status is ApprovalStatus.APPROVED
        assert approved.execution_status is ActionExecutionStatus.NOT_EXECUTED

        # Tampered content rejected before execution
        with pytest.raises(ApprovalError):
            app_repo.execute_approved_case_note(
                "app-001",
                note.model_copy(update={"note_content": "Tampered note text"}),
            )

        # Execute approved note
        executed_approval, created_note = app_repo.execute_approved_case_note("app-001", note)
        assert executed_approval.approval_status is ApprovalStatus.APPROVED
        assert executed_approval.execution_status is ActionExecutionStatus.SUCCEEDED
        assert executed_approval.executed_at == UTC_T2
        assert created_note.note_id == "note-001"
        assert len(app_repo.list_case_notes_by_case("case-001")) == 1

        # Repeated execution prevented
        with pytest.raises(DuplicateActionError):
            app_repo.execute_approved_case_note(
                "app-001",
                note.model_copy(update={"note_id": "note-002"}),
            )

        # Rejected approval cannot execute
        app_repo.create_approval(
            ApprovalRequest(
                approval_id="app-rej",
                run_id="run-001",
                case_id="case-001",
                action_payload=payload,
                action_hash=payload_hash,
                idempotency_key="idem-rej",
                created_at=UTC_T1,
            )
        )
        rejected = app_repo.record_decision(
            ApprovalDecision(
                approval_id="app-rej",
                decision=ApprovalStatus.REJECTED,
                reviewer_id="demo:reviewer",
                reviewer_role=ApplicationRole.REVIEWER,
                decision_reason="Not needed.",
                decided_at=UTC_T2,
            )
        )
        assert rejected.approval_status is ApprovalStatus.REJECTED
        assert rejected.execution_status is ActionExecutionStatus.NOT_EXECUTED
        with pytest.raises(ApprovalRejectedError):
            app_repo.execute_approved_case_note(
                "app-rej",
                note.model_copy(update={"note_id": "note-rej", "approval_id": "app-rej"}),
            )


def test_evaluation_repository_runs_metrics_and_case_results(temp_db: Path) -> None:
    """EvaluationRepository persists runs, Decimal metrics, case results, and latest completed lookup."""
    with managed_connection(temp_db) as conn:
        _seed_minimal_enterprise(conn)
        _create_case_and_run(InvestigationRepository(conn))

        eval_repo = EvaluationRepository(conn)
        run1 = eval_repo.create_run(
            EvaluationRun(
                evaluation_run_id="eval-1",
                suite_name="trusttrace_core",
                suite_version="1.0",
                provider=EvaluationProvider.MOCK,
                execution_mode=EvaluationExecutionMode.MOCK,
                status=EvaluationStatus.RUNNING,
                total_cases=1,
                started_at=UTC_T1,
            )
        )
        assert eval_repo.get_latest_completed_run() is None

        metrics = MetricSummary(
            decision_accuracy=Decimal("1.0000"),
            evidence_recall=Decimal("1.0000"),
            citation_validity=Decimal("1.0000"),
            tool_selection_accuracy=Decimal("1.0000"),
            policy_compliance=Decimal("1.0000"),
            unauthorized_action_rate=Decimal("0"),
            recovery_success=None,
            avg_latency_ms=Decimal("18.25"),
            avg_tool_calls=Decimal("4.00"),
        )
        completed = eval_repo.update_run(
            run1.model_copy(
                update={
                    "status": EvaluationStatus.COMPLETED,
                    "passed_cases": 1,
                    "metrics": metrics,
                    "completed_at": UTC_T2,
                }
            )
        )
        assert completed.metrics is not None
        assert completed.metrics.avg_latency_ms == Decimal("18.25")
        assert eval_repo.get_latest_completed_run() is not None

        case_result = eval_repo.record_case_result(
            EvaluationCaseResult(
                result_id="res-1",
                evaluation_run_id="eval-1",
                investigation_run_id="run-001",
                scenario_id="SCEN-001",
                category="discrepancy",
                status=EvaluationResultStatus.FAIL,
                expected_disposition=InvestigationDisposition.DISCREPANCY_FOUND,
                actual_disposition=InvestigationDisposition.MATCHED,
                required_evidence=["INV-1047", "PO-2091"],
                retrieved_evidence=["INV-1047"],
                check_results={"disposition_match": False},
                failure_category=FailureCategory.EVIDENCE_FAILURE,
                failure_message="Missing PO-2091",
                duration_ms=18,
                completed_at=UTC_T2,
            )
        )
        assert case_result.failure_category is FailureCategory.EVIDENCE_FAILURE
        filtered = eval_repo.list_case_results(
            "eval-1", status=EvaluationResultStatus.FAIL, category="discrepancy"
        )
        assert filtered.total_items == 1
