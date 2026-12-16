"""Approval-gated case-note tool contract (API.md §7.6)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, field_validator

from trusttrace.domain.exceptions import ApprovalRequiredError
from trusttrace.domain.models.evidence import ToolOutput
from trusttrace.domain.policies import validate_identifier, validate_non_empty_str


class CreateCaseNoteArgs(BaseModel):
    """Validated input schema for the approval-gated create_case_note tool."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    case_id: str
    run_id: str
    note_content: str
    approval_id: str | None = None
    idempotency_key: str | None = None

    @field_validator("case_id", "run_id", mode="before")
    @classmethod
    def _validate_required_ids(cls, value: object, info: object) -> str:
        field_name = getattr(info, "field_name", "id")
        return validate_identifier(value, field_name)

    @field_validator("approval_id", "idempotency_key", mode="before")
    @classmethod
    def _validate_optional_ids(cls, value: object, info: object) -> str | None:
        if value is None:
            return None
        field_name = getattr(info, "field_name", "id")
        return validate_identifier(value, field_name)

    @field_validator("note_content", mode="before")
    @classmethod
    def _validate_note_content(cls, value: object) -> str:
        return validate_non_empty_str(value, "note_content", max_length=4000)


def create_case_note(args: CreateCaseNoteArgs) -> ToolOutput:
    """Reject direct agent execution of create_case_note; writes require Phase 5 ApprovalService."""
    raise ApprovalRequiredError(
        "create_case_note is an approval-gated write operation and cannot execute directly "
        "without explicit human approval.",
        details={"case_id": args.case_id, "run_id": args.run_id},
    )
