"""LangGraph shared investigation state and domain-model validation bridge."""

from __future__ import annotations

from typing import TypedDict

from trusttrace.domain.enums import (
    ActionExecutionStatus,
    ApprovalStatus,
    ErrorCode,
    InvestigationDisposition,
    InvestigationStatus,
)
from trusttrace.domain.models.approval import ApprovedActionPayload
from trusttrace.domain.models.evidence import (
    EvidenceRecord,
    EvidenceReference,
    ToolExecutionEvent,
    ToolOutput,
)
from trusttrace.domain.models.investigation import (
    AgentStateModel,
    InvestigationPlan,
    InvestigationReport,
    ParsedRequest,
)
from trusttrace.domain.models.invoice import InvoiceVariance
from trusttrace.domain.models.policy import PolicyEvaluationResult
from trusttrace.services.decision_engine import DecisionResult
from trusttrace.services.evidence_verifier import EvidenceVerificationResult


class InvestigationGraphState(TypedDict, total=False):
    """Typed LangGraph state containing only structured, inspectable execution data.

    Hidden model chain-of-thought is never stored in graph state.
    """

    run_id: str
    case_id: str
    invoice_id: str | None
    user_request: str
    parsed_request: ParsedRequest | None
    investigation_plan: InvestigationPlan | None
    current_step: str | None
    completed_steps: list[str]
    tool_observations: list[ToolOutput]
    evidence_ledger: list[EvidenceRecord]
    evidence_references: list[EvidenceReference]
    tool_trace: list[ToolExecutionEvent]
    verification_result: EvidenceVerificationResult | None
    policy_result: PolicyEvaluationResult | None
    variance: InvoiceVariance | None
    decision_result: DecisionResult | None
    decision: InvestigationDisposition | None
    confidence: str | None
    unresolved_questions: list[str]
    approval_status: ApprovalStatus | None
    execution_status: ActionExecutionStatus | None
    approval_id: str | None
    executed_note_id: str | None
    approval_decision_reason: str | None
    pending_approval_action: ApprovedActionPayload | None
    final_report: InvestigationReport | None
    status: InvestigationStatus
    tool_call_count: int
    retry_count: int
    replan_count: int
    last_error_code: ErrorCode | None
    last_error_message: str | None
    lookup_failed: bool
    needs_replan: bool
    approval_requested: bool
    fatal_error: bool
    provider_name: str
    is_mock_mode: bool
    prompt_version: str


def create_initial_state(
    *,
    run_id: str,
    case_id: str,
    user_request: str,
    invoice_id: str | None = None,
    provider_name: str = "MOCK",
    is_mock_mode: bool = True,
    prompt_version: str = "v1.0",
) -> InvestigationGraphState:
    """Create a clean, isolated initial state dictionary for a single investigation run."""
    return InvestigationGraphState(
        run_id=run_id,
        case_id=case_id,
        invoice_id=invoice_id,
        user_request=user_request,
        parsed_request=None,
        investigation_plan=None,
        current_step="REQUEST_PARSER",
        completed_steps=[],
        tool_observations=[],
        evidence_ledger=[],
        evidence_references=[],
        tool_trace=[],
        verification_result=None,
        policy_result=None,
        variance=None,
        decision_result=None,
        decision=None,
        confidence=None,
        unresolved_questions=[],
        approval_status=None,
        execution_status=None,
        approval_id=None,
        executed_note_id=None,
        approval_decision_reason=None,
        pending_approval_action=None,
        final_report=None,
        status=InvestigationStatus.CREATED,
        tool_call_count=0,
        retry_count=0,
        replan_count=0,
        last_error_code=None,
        last_error_message=None,
        lookup_failed=False,
        needs_replan=False,
        approval_requested=False,
        fatal_error=False,
        provider_name=provider_name,
        is_mock_mode=is_mock_mode,
        prompt_version=prompt_version,
    )


def validate_agent_state(state: InvestigationGraphState) -> AgentStateModel:
    """Validate LangGraph state against the canonical Pydantic AgentStateModel contract."""
    return AgentStateModel(
        run_id=state["run_id"],
        case_id=state["case_id"],
        user_request=state["user_request"],
        investigation_plan=state.get("investigation_plan"),
        current_step=state.get("current_step"),
        completed_steps=list(state.get("completed_steps", [])),
        evidence_ledger=list(state.get("evidence_ledger", [])),
        tool_trace=list(state.get("tool_trace", [])),
        decision=state.get("decision"),
        confidence=state.get("confidence"),
        unresolved_questions=list(state.get("unresolved_questions", [])),
        approval_status=state.get("approval_status"),
        final_report=state.get("final_report"),
        tool_call_count=state.get("tool_call_count", 0),
        retry_count=state.get("retry_count", 0),
        replan_count=state.get("replan_count", 0),
    )
