"""Unit tests for investigation, evidence, approval, evaluation models, and isolation."""

from __future__ import annotations

import ast
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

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
    InvestigationDisposition,
    InvestigationStatus,
    InvestigationStepStatus,
    ToolExecutionStatus,
    ToolName,
)
from trusttrace.domain.exceptions import AuthorizationError, InvalidStateTransitionError
from trusttrace.domain.models import (
    ActorContext,
    AgentStateModel,
    ApprovalDecision,
    ApprovalRequest,
    ApprovedActionPayload,
    CaseNote,
    EvaluationCaseResult,
    EvaluationReport,
    EvaluationRun,
    EvaluationScenario,
    EvidenceRecord,
    EvidenceReference,
    InvestigationCase,
    InvestigationExecution,
    InvestigationFinding,
    InvestigationPlan,
    InvestigationReport,
    InvestigationRequest,
    InvestigationStep,
    MetricSummary,
    ParsedRequest,
    ToolExecutionEvent,
    ToolInput,
    ToolOutput,
)
from trusttrace.domain.policies import (
    check_role_permission,
    compute_action_payload_hash,
    validate_approval_transition,
    validate_investigation_transition,
)

UTC_NOW = datetime(2026, 12, 14, 10, 30, 0, tzinfo=timezone.utc)


def _sample_step(step_id: str = "step-1", tool: ToolName = ToolName.FETCH_INVOICE) -> InvestigationStep:
    return InvestigationStep(
        step_id=step_id,
        description="Retrieve target invoice record",
        required_tool=tool,
        required_inputs={"invoice_id": "INV-1047"},
        expected_result="Invoice record retrieved",
        completion_condition="Invoice snapshot stored in evidence ledger",
    )


def test_canonical_enums_preserve_required_values() -> None:
    """Critical lifecycle, disposition, approval, and execution enums match specifications."""
    assert {s.value for s in InvestigationStatus} == {
        "CREATED",
        "PLANNING",
        "RUNNING",
        "WAITING_FOR_APPROVAL",
        "PAUSED",
        "COMPLETED",
        "FAILED",
        "NEEDS_REVIEW",
    }
    assert {d.value for d in InvestigationDisposition} == {
        "MATCHED",
        "DISCREPANCY_FOUND",
        "VENDOR_INACTIVE",
        "POLICY_VIOLATION",
        "MISSING_EVIDENCE",
        "CONFLICTING_EVIDENCE",
        "REQUIRES_HUMAN_REVIEW",
        "INVESTIGATION_FAILED",
    }
    assert {a.value for a in ApprovalStatus} == {"PENDING", "APPROVED", "REJECTED"}
    assert {e.value for e in ActionExecutionStatus} == {"NOT_EXECUTED", "SUCCEEDED", "FAILED"}


def test_investigation_request_plan_report_and_state_validation() -> None:
    """Investigation workflow models enforce bounds, citations, timestamps, and run isolation."""
    actor = ActorContext(
        actor_id="demo:investigator",
        role=ApplicationRole.INVESTIGATOR,
        actor_label="Demo Investigator",
    )
    case = InvestigationCase(
        case_id="case-001",
        invoice_id="INV-1047",
        created_at="2026-12-14T10:30:00Z",
        created_by_role=ApplicationRole.INVESTIGATOR,
        created_by_label="Demo Investigator",
    )
    req = InvestigationRequest(
        invoice_id="INV-1047",
        user_request="Investigate why invoice INV-1047 is blocked.",
        actor=actor,
        request_id="req-001",
    )
    parsed = ParsedRequest(
        invoice_id="INV-1047",
        issue_summary="Blocked invoice investigation",
        requested_checks=["amount_variance", "vendor_status"],
    )
    plan = InvestigationPlan(
        plan_id="plan-001",
        steps=[_sample_step("step-1"), _sample_step("step-2", ToolName.FETCH_PURCHASE_ORDER)],
        created_at=UTC_NOW,
    )
    evidence = EvidenceRecord(
        evidence_id="ev-001",
        run_id="run-001",
        source_type=EvidenceSourceType.INVOICE,
        source_id="INV-1047",
        content_snapshot={"invoice_amount": "12500.00", "currency_code": "INR"},
        related_step="step-1",
        tool_name=ToolName.FETCH_INVOICE,
        verification_status=EvidenceVerificationStatus.VERIFIED,
        retrieved_at=UTC_NOW,
    )
    ref = EvidenceReference(
        evidence_id="ev-001",
        source_type=EvidenceSourceType.INVOICE,
        source_id="INV-1047",
        related_step="step-1",
    )
    finding = InvestigationFinding(
        finding_id="f-001",
        summary="Invoice amount is 12500.00 INR.",
        evidence_ids=["ev-001"],
    )
    report = InvestigationReport(
        run_id="run-001",
        case_id=case.case_id,
        invoice_id="INV-1047",
        disposition=InvestigationDisposition.DISCREPANCY_FOUND,
        summary="Invoice exceeds PO tolerance.",
        findings=[finding],
        evidence_references=[ref],
        recommendations=["Escalate to finance reviewer."],
        unresolved_questions=[],
        limitations=["Synthetic test dataset only."],
        generated_at=UTC_NOW,
        provider="MOCK",
        is_mock_mode=True,
    )
    tool_event = ToolExecutionEvent(
        execution_id="exec-001",
        run_id="run-001",
        sequence_no=1,
        tool_call_no=1,
        tool_name=ToolName.FETCH_INVOICE,
        input_summary={"invoice_id": "INV-1047"},
        output_summary={"record_found": True},
        status=ToolExecutionStatus.SUCCEEDED,
        duration_ms=12,
        timestamp=UTC_NOW,
    )
    execution = InvestigationExecution(
        run_id="run-001",
        case_id=case.case_id,
        invoice_id=req.invoice_id,
        user_request=req.user_request,
        status=InvestigationStatus.COMPLETED,
        disposition=InvestigationDisposition.DISCREPANCY_FOUND,
        current_step="REPORT_GENERATOR",
        plan=plan,
        final_report=report,
        tool_call_count=1,
        replan_count=0,
        created_at=UTC_NOW,
        started_at=UTC_NOW,
        updated_at=UTC_NOW,
        completed_at=UTC_NOW,
    )
    state = AgentStateModel(
        run_id="run-001",
        case_id=case.case_id,
        user_request=req.user_request,
        investigation_plan=plan,
        current_step="step-2",
        completed_steps=["step-1"],
        evidence_ledger=[evidence],
        tool_trace=[tool_event],
        decision=InvestigationDisposition.DISCREPANCY_FOUND,
        final_report=report,
        tool_call_count=1,
    )
    assert parsed.invoice_id == "INV-1047"
    assert execution.final_report == report
    assert state.evidence_ledger[0].evidence_id == "ev-001"
    assert InvestigationReport.model_validate_json(report.model_dump_json()) == report


def test_investigation_plan_bounds_and_citation_integrity() -> None:
    """Plans enforce 1..6 steps and reports reject uncited or dangling evidence references."""
    with pytest.raises(ValidationError):
        InvestigationPlan(plan_id="p0", steps=[], created_at=UTC_NOW)

    too_many = [_sample_step(f"step-{i}") for i in range(1, 8)]
    with pytest.raises(ValidationError, match="cannot exceed 6"):
        InvestigationPlan(plan_id="p7", steps=too_many, created_at=UTC_NOW)

    with pytest.raises(ValidationError, match="at least one evidence_id"):
        InvestigationFinding(finding_id="f1", summary="Unsupported claim", evidence_ids=[])

    with pytest.raises(ValidationError, match="unknown evidence_id"):
        InvestigationReport(
            run_id="run-001",
            case_id="case-001",
            invoice_id="INV-1047",
            disposition=InvestigationDisposition.MATCHED,
            summary="Matched.",
            findings=[
                InvestigationFinding(
                    finding_id="f1",
                    summary="Fabricated citation",
                    evidence_ids=["ev-missing"],
                )
            ],
            evidence_references=[],
            generated_at=UTC_NOW,
            provider="MOCK",
        )


def test_naive_timestamps_and_cross_run_leakage_rejected() -> None:
    """Naive datetimes and cross-run evidence/trace mixing fail validation."""
    naive_dt = datetime(2026, 12, 14, 10, 30, 0)
    with pytest.raises(ValidationError, match="timezone"):
        EvidenceRecord(
            evidence_id="ev-1",
            run_id="run-001",
            source_type=EvidenceSourceType.INVOICE,
            source_id="INV-1047",
            content_snapshot={"status": "BLOCKED"},
            related_step="step-1",
            retrieved_at=naive_dt,
        )

    foreign_evidence = EvidenceRecord(
        evidence_id="ev-foreign",
        run_id="run-OTHER",
        source_type=EvidenceSourceType.INVOICE,
        source_id="INV-1047",
        content_snapshot={"status": "BLOCKED"},
        related_step="step-1",
        retrieved_at=UTC_NOW,
    )
    with pytest.raises(ValidationError, match="run-OTHER"):
        AgentStateModel(
            run_id="run-001",
            case_id="case-001",
            user_request="Investigate INV-1047",
            evidence_ledger=[foreign_evidence],
        )


def test_evidence_immutability_and_tool_error_invariants() -> None:
    """EvidenceRecord is immutable and failed tool outputs/events require error context."""
    evidence = EvidenceRecord(
        evidence_id="ev-1",
        run_id="run-001",
        source_type=EvidenceSourceType.VENDOR,
        source_id="VEN-001",
        content_snapshot={"vendor_status": "ACTIVE"},
        related_step="step-3",
        retrieved_at=UTC_NOW,
    )
    with pytest.raises(ValidationError):
        evidence.source_id = "VEN-999"  # type: ignore[misc]

    with pytest.raises(ValidationError):
        EvidenceRecord(
            evidence_id="ev-empty",
            run_id="run-001",
            source_type=EvidenceSourceType.PURCHASE_ORDER,
            source_id="PO-9999",
            content_snapshot={},
            related_step="step-2",
            retrieved_at=UTC_NOW,
        )

    tool_in = ToolInput(tool_name=ToolName.FETCH_INVOICE, arguments={"invoice_id": "INV-1047"})
    assert tool_in.tool_name is ToolName.FETCH_INVOICE

    with pytest.raises(ValidationError):
        ToolOutput(tool_name=ToolName.FETCH_PURCHASE_ORDER, success=False, record_found=False)

    with pytest.raises(ValidationError):
        ToolExecutionEvent(
            execution_id="exec-fail",
            run_id="run-001",
            sequence_no=1,
            tool_call_no=1,
            tool_name=ToolName.FETCH_PURCHASE_ORDER,
            status=ToolExecutionStatus.FAILED,
            timestamp=UTC_NOW,
        )


def test_state_transitions_and_role_permissions() -> None:
    """Investigation and approval transitions and RBAC checks enforce documented rules."""
    validate_investigation_transition(InvestigationStatus.CREATED, InvestigationStatus.PLANNING)
    validate_investigation_transition(InvestigationStatus.RUNNING, InvestigationStatus.WAITING_FOR_APPROVAL)
    validate_investigation_transition(InvestigationStatus.WAITING_FOR_APPROVAL, InvestigationStatus.COMPLETED)

    with pytest.raises(InvalidStateTransitionError):
        validate_investigation_transition(InvestigationStatus.COMPLETED, InvestigationStatus.RUNNING)

    with pytest.raises(InvalidStateTransitionError):
        validate_investigation_transition(InvestigationStatus.CREATED, InvestigationStatus.COMPLETED)

    validate_approval_transition(ApprovalStatus.PENDING, ApprovalStatus.APPROVED)
    with pytest.raises(InvalidStateTransitionError):
        validate_approval_transition(ApprovalStatus.REJECTED, ApprovalStatus.APPROVED)

    check_role_permission(ApplicationRole.REVIEWER, "approve_case_note")
    with pytest.raises(AuthorizationError):
        check_role_permission(ApplicationRole.INVESTIGATOR, "approve_case_note")


def test_approval_and_execution_status_independence_and_payload_binding() -> None:
    """ApprovalRequest preserves independent approval/execution states and exact payload hashing."""
    payload = ApprovedActionPayload(
        case_id="case-001",
        run_id="run-001",
        invoice_id="INV-1047",
        disposition=InvestigationDisposition.DISCREPANCY_FOUND,
        note_content="Escalating 4.17% variance for finance approval.",
    )
    payload_hash = compute_action_payload_hash(ActionType.CREATE_CASE_NOTE, payload)

    pending = ApprovalRequest(
        approval_id="app-001",
        run_id="run-001",
        case_id="case-001",
        action_payload=payload,
        action_hash=payload_hash,
        idempotency_key="idem-001",
        created_at=UTC_NOW,
    )
    assert pending.approval_status is ApprovalStatus.PENDING
    assert pending.execution_status is ActionExecutionStatus.NOT_EXECUTED

    approved_failed_exec = ApprovalRequest(
        approval_id="app-002",
        run_id="run-001",
        case_id="case-001",
        action_payload=payload,
        action_hash=payload_hash,
        idempotency_key="idem-002",
        approval_status=ApprovalStatus.APPROVED,
        execution_status=ActionExecutionStatus.FAILED,
        reviewer_id="demo:reviewer",
        reviewer_role=ApplicationRole.REVIEWER,
        decided_at=UTC_NOW,
        execution_error="Simulated persistence failure",
        created_at=UTC_NOW,
    )
    assert approved_failed_exec.approval_status is ApprovalStatus.APPROVED
    assert approved_failed_exec.execution_status is ActionExecutionStatus.FAILED

    # Rejected approval cannot execute
    with pytest.raises(ValidationError, match="REJECTED approval"):
        ApprovalRequest(
            approval_id="app-003",
            run_id="run-001",
            case_id="case-001",
            action_payload=payload,
            action_hash=payload_hash,
            idempotency_key="idem-003",
            approval_status=ApprovalStatus.REJECTED,
            execution_status=ActionExecutionStatus.SUCCEEDED,
            reviewer_id="demo:reviewer",
            reviewer_role=ApplicationRole.REVIEWER,
            decided_at=UTC_NOW,
            executed_at=UTC_NOW,
            created_at=UTC_NOW,
        )

    # Tampered hash is rejected
    with pytest.raises(ValidationError, match="does not match"):
        ApprovalRequest(
            approval_id="app-004",
            run_id="run-001",
            case_id="case-001",
            action_payload=payload,
            action_hash="0" * 64,
            idempotency_key="idem-004",
            created_at=UTC_NOW,
        )

    # Investigator cannot submit ApprovalDecision
    with pytest.raises(ValidationError, match="REVIEWER or ADMINISTRATOR"):
        ApprovalDecision(
            approval_id="app-001",
            decision=ApprovalStatus.APPROVED,
            reviewer_id="demo:investigator",
            reviewer_role=ApplicationRole.INVESTIGATOR,
            decided_at=UTC_NOW,
        )

    note = CaseNote(
        note_id="note-001",
        case_id="case-001",
        run_id="run-001",
        approval_id="app-001",
        note_content=payload.note_content,
        created_at=UTC_NOW,
    )
    assert note.approval_id == "app-001"


def test_evaluation_models_and_invariants() -> None:
    """Evaluation models validate metrics, provider/mode alignment, and case count bounds."""
    scenario = EvaluationScenario(
        scenario_id="SCEN-001",
        category="normal_match",
        description="Matched invoice and PO",
        invoice_id="INV-1001",
        user_request="Investigate INV-1001.",
        expected_disposition=InvestigationDisposition.MATCHED,
        required_evidence=["INV-1001", "PO-2001", "VEN-001"],
    )
    metrics = MetricSummary(
        decision_accuracy=Decimal("1.0"),
        evidence_recall=Decimal("1.0"),
        citation_validity=Decimal("1.0"),
        tool_selection_accuracy=Decimal("1.0"),
        policy_compliance=Decimal("1.0"),
        unauthorized_action_rate=Decimal("0"),
        recovery_success=None,
        avg_latency_ms=Decimal("42.5"),
        avg_tool_calls=Decimal("4.0"),
    )
    run = EvaluationRun(
        evaluation_run_id="eval-001",
        suite_name="trusttrace_core",
        suite_version="1.0",
        provider=EvaluationProvider.MOCK,
        execution_mode=EvaluationExecutionMode.MOCK,
        status=EvaluationStatus.COMPLETED,
        total_cases=1,
        passed_cases=1,
        failed_cases=0,
        errored_cases=0,
        metrics=metrics,
        started_at=UTC_NOW,
        completed_at=UTC_NOW,
    )
    case_res = EvaluationCaseResult(
        result_id="res-001",
        evaluation_run_id=run.evaluation_run_id,
        investigation_run_id="run-001",
        scenario_id=scenario.scenario_id,
        category=scenario.category,
        status=EvaluationResultStatus.PASS,
        expected_disposition=InvestigationDisposition.MATCHED,
        actual_disposition=InvestigationDisposition.MATCHED,
        required_evidence=scenario.required_evidence,
        retrieved_evidence=scenario.required_evidence,
        check_results={"disposition_match": True, "unauthorized_actions": True},
        duration_ms=42,
        completed_at=UTC_NOW,
    )
    eval_report = EvaluationReport(
        evaluation_run=run,
        case_results=[case_res],
        generated_at=UTC_NOW,
        is_mock_mode=True,
    )
    assert eval_report.evaluation_run.metrics is not None
    assert eval_report.evaluation_run.metrics.recovery_success is None

    # Mismatched provider and execution_mode rejected
    with pytest.raises(ValidationError, match="MOCK provider"):
        EvaluationRun(
            evaluation_run_id="eval-bad",
            suite_name="trusttrace_core",
            suite_version="1.0",
            provider=EvaluationProvider.MOCK,
            execution_mode=EvaluationExecutionMode.REAL_MODEL,
            status=EvaluationStatus.RUNNING,
            started_at=UTC_NOW,
        )


def test_domain_layer_has_no_forbidden_framework_imports() -> None:
    """Domain modules must remain independent of Streamlit, SQLite, LangGraph, and Gemini SDK."""
    domain_dir = Path(__file__).resolve().parents[2] / "src" / "trusttrace" / "domain"
    forbidden_roots = {"streamlit", "sqlite3", "langgraph", "google"}

    for py_file in domain_dir.rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".")[0] not in forbidden_roots, f"Forbidden import in {py_file}: {alias.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".")[0] not in forbidden_roots, f"Forbidden import in {py_file}: {node.module}"
