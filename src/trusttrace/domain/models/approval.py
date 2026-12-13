"""Human approval, action payload binding, and case-note domain models."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from trusttrace.domain.enums import (
    ActionExecutionStatus,
    ActionType,
    ApplicationRole,
    ApprovalStatus,
    InvestigationDisposition,
)
from trusttrace.domain.policies import (
    INVOICE_ID_PATTERN,
    SHA256_HEX_PATTERN,
    compute_action_payload_hash,
    validate_approval_transition,
    validate_identifier,
    validate_non_empty_str,
    validate_utc_datetime,
)


class ApprovedActionPayload(BaseModel):
    """Exact payload bound to a CREATE_CASE_NOTE approval request."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    case_id: str
    run_id: str
    invoice_id: str | None = None
    disposition: InvestigationDisposition
    note_content: str

    @field_validator("case_id", "run_id", mode="before")
    @classmethod
    def _validate_ids(cls, value: object, info: object) -> str:
        field_name = getattr(info, "field_name", "id")
        return validate_identifier(value, field_name)

    @field_validator("invoice_id", mode="before")
    @classmethod
    def _validate_invoice_id(cls, value: object) -> str | None:
        if value is None:
            return None
        return validate_identifier(value, "invoice_id", pattern=INVOICE_ID_PATTERN)

    @field_validator("note_content", mode="before")
    @classmethod
    def _validate_note_content(cls, value: object) -> str:
        return validate_non_empty_str(value, "note_content", max_length=4000)


class ApprovalRequest(BaseModel):
    """Approval request keeping approval_status and execution_status strictly separate (DATABASE.md §6.5)."""

    model_config = ConfigDict(extra="forbid")

    approval_id: str
    run_id: str
    case_id: str
    action_type: ActionType = ActionType.CREATE_CASE_NOTE
    action_payload: ApprovedActionPayload
    action_hash: str
    idempotency_key: str
    approval_status: ApprovalStatus = ApprovalStatus.PENDING
    execution_status: ActionExecutionStatus = ActionExecutionStatus.NOT_EXECUTED
    reviewer_id: str | None = None
    reviewer_role: ApplicationRole | None = None
    reviewer_label: str | None = None
    decision_reason: str | None = None
    created_at: datetime
    decided_at: datetime | None = None
    executed_at: datetime | None = None
    execution_error: str | None = None

    @field_validator("approval_id", "run_id", "case_id", "idempotency_key", mode="before")
    @classmethod
    def _validate_ids(cls, value: object, info: object) -> str:
        field_name = getattr(info, "field_name", "id")
        return validate_identifier(value, field_name)

    @field_validator("action_hash", mode="before")
    @classmethod
    def _validate_hash_format(cls, value: object) -> str:
        cleaned = validate_non_empty_str(value, "action_hash").lower()
        if not SHA256_HEX_PATTERN.fullmatch(cleaned):
            raise ValueError("action_hash must be a valid 64-character SHA-256 hex digest.")
        return cleaned

    @field_validator("created_at", mode="before")
    @classmethod
    def _validate_created_at(cls, value: object) -> datetime:
        return validate_utc_datetime(value, "created_at")

    @field_validator("decided_at", "executed_at", mode="before")
    @classmethod
    def _validate_optional_timestamps(cls, value: object, info: object) -> datetime | None:
        if value is None:
            return None
        field_name = getattr(info, "field_name", "timestamp")
        return validate_utc_datetime(value, field_name)

    @model_validator(mode="after")
    def _validate_approval_invariants(self) -> ApprovalRequest:
        if self.action_payload.run_id != self.run_id or self.action_payload.case_id != self.case_id:
            raise ValueError("action_payload run_id and case_id must match ApprovalRequest run_id and case_id.")

        expected_hash = compute_action_payload_hash(self.action_type, self.action_payload)
        if self.action_hash != expected_hash:
            raise ValueError("action_hash does not match the canonical hash of action_payload.")

        if self.approval_status == ApprovalStatus.PENDING and self.execution_status != ActionExecutionStatus.NOT_EXECUTED:
            raise ValueError("A PENDING approval must have execution_status=NOT_EXECUTED.")

        if self.approval_status == ApprovalStatus.REJECTED and self.execution_status != ActionExecutionStatus.NOT_EXECUTED:
            raise ValueError("A REJECTED approval must never execute (execution_status must be NOT_EXECUTED).")

        if self.approval_status in {ApprovalStatus.APPROVED, ApprovalStatus.REJECTED}:
            if self.reviewer_role not in {ApplicationRole.REVIEWER, ApplicationRole.ADMINISTRATOR}:
                raise ValueError("Decided approvals require reviewer_role to be REVIEWER or ADMINISTRATOR.")
            if self.decided_at is None:
                raise ValueError("decided_at is required once an approval has been approved or rejected.")

        if self.execution_status == ActionExecutionStatus.SUCCEEDED:
            if self.approval_status != ApprovalStatus.APPROVED:
                raise ValueError("execution_status=SUCCEEDED requires approval_status=APPROVED.")
            if self.executed_at is None:
                raise ValueError("executed_at is required when execution_status=SUCCEEDED.")

        return self

    def validate_transition(self, target_status: ApprovalStatus) -> None:
        """Validate transition from current approval_status to target_status."""
        validate_approval_transition(self.approval_status, target_status)


class ApprovalDecision(BaseModel):
    """Explicit human decision submitted to approve or reject a pending action (API.md §8.4-8.5)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    approval_id: str
    decision: ApprovalStatus
    reviewer_id: str
    reviewer_role: ApplicationRole
    reviewer_label: str | None = None
    decision_reason: str | None = None
    decided_at: datetime

    @field_validator("approval_id", mode="before")
    @classmethod
    def _validate_approval_id(cls, value: object) -> str:
        return validate_identifier(value, "approval_id")

    @field_validator("reviewer_id", mode="before")
    @classmethod
    def _validate_reviewer_id(cls, value: object) -> str:
        return validate_non_empty_str(value, "reviewer_id", max_length=120)

    @field_validator("decided_at", mode="before")
    @classmethod
    def _validate_decided_at(cls, value: object) -> datetime:
        return validate_utc_datetime(value, "decided_at")

    @model_validator(mode="after")
    def _validate_decision_rules(self) -> ApprovalDecision:
        if self.decision == ApprovalStatus.PENDING:
            raise ValueError("ApprovalDecision.decision must be APPROVED or REJECTED, not PENDING.")
        if self.reviewer_role not in {ApplicationRole.REVIEWER, ApplicationRole.ADMINISTRATOR}:
            raise ValueError("Only REVIEWER or ADMINISTRATOR roles may submit an approval decision.")
        return self


class CaseNote(BaseModel):
    """Persisted internal case note authorized by one approved operation (DATABASE.md §6.6)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    note_id: str
    case_id: str
    run_id: str
    approval_id: str
    note_content: str
    created_at: datetime

    @field_validator("note_id", "case_id", "run_id", "approval_id", mode="before")
    @classmethod
    def _validate_ids(cls, value: object, info: object) -> str:
        field_name = getattr(info, "field_name", "id")
        return validate_identifier(value, field_name)

    @field_validator("note_content", mode="before")
    @classmethod
    def _validate_note_content(cls, value: object) -> str:
        return validate_non_empty_str(value, "note_content", max_length=4000)

    @field_validator("created_at", mode="before")
    @classmethod
    def _validate_created_at(cls, value: object) -> datetime:
        return validate_utc_datetime(value, "created_at")
