"""Approval application service enforcing authorization, hash binding, and idempotency (API.md §8)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime

from pydantic import BaseModel, ConfigDict, ValidationError as PydanticValidationError

from trusttrace.application.investigation_service import InvestigationService
from trusttrace.domain.enums import (
    ActionExecutionStatus,
    ActionType,
    ApprovalStatus,
    ErrorCode,
    InvestigationStatus,
    ToolExecutionStatus,
    ToolName,
)
from trusttrace.domain.exceptions import (
    ApprovalError,
    ApprovalRejectedError,
    DuplicateActionError,
    PersistenceError,
    RecordNotFoundError,
    TrustTraceError,
)
from trusttrace.domain.models.approval import (
    ApprovalDecision,
    ApprovalRequest,
    ApprovedActionPayload,
    CaseNote,
)
from trusttrace.domain.models.evidence import ToolExecutionEvent
from trusttrace.domain.models.investigation import ActorContext, InvestigationExecution
from trusttrace.domain.policies import check_role_permission, compute_action_payload_hash
from trusttrace.infrastructure.database.repositories._helpers import (
    DEFAULT_PAGE,
    DEFAULT_PAGE_SIZE,
    Page,
)
from trusttrace.infrastructure.database.repositories.approval_repository import ApprovalRepository
from trusttrace.infrastructure.database.repositories.audit_repository import AuditRepository
from trusttrace.infrastructure.database.repositories.investigation_repository import (
    InvestigationRepository,
)
from trusttrace.utils.datetime_utils import utc_now
from trusttrace.utils.identifiers import generate_uuid

logger = logging.getLogger(__name__)


class ApprovalOutcome(BaseModel):
    """Typed result of an approval, rejection, or approved case-note execution."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    approval: ApprovalRequest
    case_note: CaseNote | None = None
    investigation: InvestigationExecution | None = None


class ApprovalService:
    """Authoritative backend gate controlling case-note approvals and writes."""

    def __init__(
        self,
        *,
        approval_repo: ApprovalRepository,
        investigation_repo: InvestigationRepository,
        audit_repo: AuditRepository,
        investigation_service: InvestigationService | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._approval_repo = approval_repo
        self._investigation_repo = investigation_repo
        self._audit_repo = audit_repo
        self._investigation_service = investigation_service
        self._clock = clock or utc_now

    def create_approval_request(
        self,
        *,
        run_id: str,
        case_id: str,
        payload: ApprovedActionPayload,
        idempotency_key: str | None = None,
    ) -> ApprovalRequest:
        """Create a pending case-note approval bound to the exact action payload hash."""
        execution = self._investigation_repo.get_by_run_id(run_id)
        if execution is None:
            raise RecordNotFoundError(
                f"Investigation run '{run_id}' was not found.",
                details={"run_id": run_id},
            )
        if execution.case_id != case_id or payload.run_id != run_id or payload.case_id != case_id:
            raise ApprovalError(
                "Approval request run_id and case_id do not match the target investigation.",
                error_code=ErrorCode.APPROVAL_CONTEXT_MISMATCH,
            )

        action_hash = compute_action_payload_hash(ActionType.CREATE_CASE_NOTE, payload)
        key = idempotency_key or f"create_case_note:{run_id}:{case_id}"

        existing = self._approval_repo.get_by_idempotency_key(key)
        if existing is not None:
            if (
                existing.run_id == run_id
                and existing.case_id == case_id
                and existing.action_hash == action_hash
            ):
                return existing
            raise DuplicateActionError(
                f"Idempotency key '{key}' is already bound to a different approval action.",
                details={"approval_id": existing.approval_id},
            )

        request = ApprovalRequest(
            approval_id=generate_uuid(),
            run_id=run_id,
            case_id=case_id,
            action_type=ActionType.CREATE_CASE_NOTE,
            action_payload=payload,
            action_hash=action_hash,
            idempotency_key=key,
            approval_status=ApprovalStatus.PENDING,
            execution_status=ActionExecutionStatus.NOT_EXECUTED,
            created_at=self._clock(),
        )
        return self._approval_repo.create_approval(request)

    def get_pending_approvals(
        self,
        actor: ActorContext,
        *,
        run_id: str | None = None,
        page: int = DEFAULT_PAGE,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> Page[ApprovalRequest]:
        """List pending approvals for authorized reviewers and administrators."""
        check_role_permission(actor.role, "approve_case_note")
        return self._approval_repo.list_approvals(
            approval_status=ApprovalStatus.PENDING,
            run_id=run_id,
            page=page,
            page_size=page_size,
        )

    def get_approval(self, approval_id: str) -> ApprovalRequest:
        """Retrieve an approval record or raise RecordNotFoundError(APPROVAL_NOT_FOUND)."""
        try:
            approval = self._approval_repo.get_by_id(approval_id)
        except PydanticValidationError as exc:
            raise ApprovalError(
                "Stored approval action payload failed hash integrity verification.",
                error_code=ErrorCode.APPROVAL_CONTEXT_MISMATCH,
                details={"approval_id": approval_id},
            ) from exc
        if approval is None:
            raise RecordNotFoundError(
                f"Approval '{approval_id}' was not found.",
                error_code=ErrorCode.APPROVAL_NOT_FOUND,
                details={"approval_id": approval_id},
            )
        return approval

    def _validate_approval_context(
        self,
        approval: ApprovalRequest,
        *,
        expected_run_id: str | None = None,
        expected_case_id: str | None = None,
    ) -> InvestigationExecution:
        """Verify investigation association and exact action-payload hash integrity."""
        if expected_run_id is not None and approval.run_id != expected_run_id:
            raise ApprovalError(
                "Approval does not belong to the specified run_id.",
                error_code=ErrorCode.APPROVAL_CONTEXT_MISMATCH,
            )
        if expected_case_id is not None and approval.case_id != expected_case_id:
            raise ApprovalError(
                "Approval does not belong to the specified case_id.",
                error_code=ErrorCode.APPROVAL_CONTEXT_MISMATCH,
            )

        execution = self._investigation_repo.get_by_run_id(approval.run_id)
        if execution is None or execution.case_id != approval.case_id:
            raise ApprovalError(
                "Approval context does not match a valid investigation and case.",
                error_code=ErrorCode.APPROVAL_CONTEXT_MISMATCH,
            )

        recomputed_hash = compute_action_payload_hash(
            approval.action_type,
            approval.action_payload,
        )
        if approval.action_hash != recomputed_hash:
            raise ApprovalError(
                "Approval action payload failed hash integrity verification.",
                error_code=ErrorCode.APPROVAL_CONTEXT_MISMATCH,
            )
        return execution

    def _record_audit_event(
        self,
        *,
        run_id: str,
        status: ToolExecutionStatus,
        input_summary: dict[str, str | int | bool | None],
        output_summary: dict[str, str | int | bool | list[str] | None] | None = None,
        error_code: ErrorCode | None = None,
        error_message: str | None = None,
    ) -> None:
        seq = self._audit_repo.get_next_sequence_no(run_id)
        event = ToolExecutionEvent(
            execution_id=generate_uuid(),
            run_id=run_id,
            sequence_no=seq,
            tool_call_no=seq,
            tool_name=ToolName.CREATE_CASE_NOTE,
            input_summary=input_summary,
            output_summary=output_summary,
            status=status,
            error_code=error_code,
            error_message=error_message,
            duration_ms=0,
            timestamp=self._clock(),
        )
        self._audit_repo.record_tool_event(event)

    def execute_approved_case_note(
        self,
        actor: ActorContext,
        approval_id: str,
        *,
        expected_run_id: str | None = None,
        expected_case_id: str | None = None,
        simulate_write_failure: bool = False,
    ) -> ApprovalOutcome:
        """Execute an already-APPROVED CREATE_CASE_NOTE action through the restricted path."""
        check_role_permission(actor.role, "approve_case_note")
        approval = self.get_approval(approval_id)
        self._validate_approval_context(
            approval,
            expected_run_id=expected_run_id,
            expected_case_id=expected_case_id,
        )

        if approval.approval_status == ApprovalStatus.REJECTED:
            raise ApprovalRejectedError(
                "Cannot execute case note: approval was rejected.",
                details={"approval_id": approval_id},
            )
        if approval.approval_status != ApprovalStatus.APPROVED:
            raise ApprovalError(
                "Approval must be APPROVED before executing case-note creation.",
                error_code=ErrorCode.APPROVAL_REQUIRED,
                details={"approval_id": approval_id},
            )
        if approval.execution_status == ActionExecutionStatus.SUCCEEDED:
            raise DuplicateActionError(
                f"Approval '{approval_id}' has already been executed.",
                details={"approval_id": approval_id},
            )
        if approval.execution_status == ActionExecutionStatus.FAILED:
            raise ApprovalError(
                f"Approval '{approval_id}' previously failed execution and requires explicit reconciliation.",
                error_code=ErrorCode.INVALID_RUN_STATE,
                details={"approval_id": approval_id},
            )

        now = self._clock()
        if simulate_write_failure:
            failed_approval = self._approval_repo.mark_execution_failed(
                approval_id,
                "Simulated persistence failure during approved case-note write.",
                now,
            )
            self._record_audit_event(
                run_id=approval.run_id,
                status=ToolExecutionStatus.FAILED,
                input_summary={
                    "approval_id": approval_id,
                    "case_id": approval.case_id,
                    "action_type": approval.action_type.value,
                },
                error_code=ErrorCode.DATABASE_ERROR,
                error_message="Case-note execution failed after approval.",
            )
            return ApprovalOutcome(approval=failed_approval, case_note=None)

        note = CaseNote(
            note_id=generate_uuid(),
            case_id=approval.case_id,
            run_id=approval.run_id,
            approval_id=approval.approval_id,
            note_content=approval.action_payload.note_content,
            created_at=now,
        )
        try:
            executed_approval, created_note = self._approval_repo.execute_approved_case_note(
                approval_id,
                note,
            )
        except PersistenceError as exc:
            failed_approval = self._approval_repo.mark_execution_failed(
                approval_id,
                exc.message,
                now,
            )
            self._record_audit_event(
                run_id=approval.run_id,
                status=ToolExecutionStatus.FAILED,
                input_summary={
                    "approval_id": approval_id,
                    "case_id": approval.case_id,
                    "action_type": approval.action_type.value,
                },
                error_code=exc.error_code,
                error_message=exc.message,
            )
            return ApprovalOutcome(approval=failed_approval, case_note=None)

        self._record_audit_event(
            run_id=approval.run_id,
            status=ToolExecutionStatus.SUCCEEDED,
            input_summary={
                "approval_id": approval_id,
                "case_id": approval.case_id,
                "action_type": approval.action_type.value,
            },
            output_summary={
                "note_id": created_note.note_id,
                "execution_status": ActionExecutionStatus.SUCCEEDED.value,
            },
        )
        logger.info(
            "Executed approved case note note_id=%s approval_id=%s",
            created_note.note_id,
            approval_id,
        )
        return ApprovalOutcome(approval=executed_approval, case_note=created_note)

    def approve_case_note(
        self,
        actor: ActorContext,
        approval_id: str,
        *,
        decision_reason: str | None = None,
        expected_run_id: str | None = None,
        expected_case_id: str | None = None,
        resume_run: bool = True,
        simulate_write_failure: bool = False,
    ) -> ApprovalOutcome:
        """Approve a pending case-note request, execute it safely, and resume the graph."""
        check_role_permission(actor.role, "approve_case_note")
        approval = self.get_approval(approval_id)
        execution = self._validate_approval_context(
            approval,
            expected_run_id=expected_run_id,
            expected_case_id=expected_case_id,
        )

        decision = ApprovalDecision(
            approval_id=approval_id,
            decision=ApprovalStatus.APPROVED,
            reviewer_id=actor.actor_id,
            reviewer_role=actor.role,
            reviewer_label=actor.actor_label,
            decision_reason=decision_reason,
            decided_at=self._clock(),
        )
        self._approval_repo.record_decision(decision)

        outcome = self.execute_approved_case_note(
            actor,
            approval_id,
            expected_run_id=expected_run_id,
            expected_case_id=expected_case_id,
            simulate_write_failure=simulate_write_failure,
        )

        updated_exec: InvestigationExecution | None = execution
        if (
            resume_run
            and self._investigation_service is not None
            and execution.status == InvestigationStatus.WAITING_FOR_APPROVAL
        ):
            updated_exec = self._investigation_service.resume_investigation(
                actor,
                execution.run_id,
                resume_payload={
                    "approval_id": outcome.approval.approval_id,
                    "approval_status": outcome.approval.approval_status.value,
                    "execution_status": outcome.approval.execution_status.value,
                    "decision_reason": outcome.approval.decision_reason,
                    "note_id": outcome.case_note.note_id if outcome.case_note else None,
                },
            )

        return ApprovalOutcome(
            approval=outcome.approval,
            case_note=outcome.case_note,
            investigation=updated_exec,
        )

    def reject_case_note(
        self,
        actor: ActorContext,
        approval_id: str,
        *,
        decision_reason: str | None = None,
        expected_run_id: str | None = None,
        expected_case_id: str | None = None,
        resume_run: bool = True,
    ) -> ApprovalOutcome:
        """Reject a pending case-note request, block any write, and resume the rejection path."""
        check_role_permission(actor.role, "reject_case_note")
        approval = self.get_approval(approval_id)
        execution = self._validate_approval_context(
            approval,
            expected_run_id=expected_run_id,
            expected_case_id=expected_case_id,
        )

        decision = ApprovalDecision(
            approval_id=approval_id,
            decision=ApprovalStatus.REJECTED,
            reviewer_id=actor.actor_id,
            reviewer_role=actor.role,
            reviewer_label=actor.actor_label,
            decision_reason=decision_reason,
            decided_at=self._clock(),
        )
        rejected_approval = self._approval_repo.record_decision(decision)
        self._record_audit_event(
            run_id=approval.run_id,
            status=ToolExecutionStatus.REJECTED,
            input_summary={
                "approval_id": approval_id,
                "case_id": approval.case_id,
                "action_type": approval.action_type.value,
            },
            error_code=ErrorCode.FORBIDDEN,
            error_message=decision_reason or "Reviewer rejected proposed case-note creation.",
        )

        updated_exec: InvestigationExecution | None = execution
        if (
            resume_run
            and self._investigation_service is not None
            and execution.status == InvestigationStatus.WAITING_FOR_APPROVAL
        ):
            updated_exec = self._investigation_service.resume_investigation(
                actor,
                execution.run_id,
                resume_payload={
                    "approval_id": rejected_approval.approval_id,
                    "approval_status": rejected_approval.approval_status.value,
                    "execution_status": rejected_approval.execution_status.value,
                    "decision_reason": rejected_approval.decision_reason,
                    "note_id": None,
                },
            )

        return ApprovalOutcome(
            approval=rejected_approval,
            case_note=None,
            investigation=updated_exec,
        )

    def get_case_notes(self, case_id: str) -> list[CaseNote]:
        """Retrieve executed case notes for a case_id."""
        return self._approval_repo.list_case_notes_by_case(case_id)
