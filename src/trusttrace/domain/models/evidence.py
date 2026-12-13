"""Evidence provenance and tool execution audit domain models."""

from __future__ import annotations

from datetime import datetime
from typing import TypeAlias

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from trusttrace.domain.enums import (
    ErrorCode,
    EvidenceSourceType,
    EvidenceVerificationStatus,
    ToolExecutionStatus,
    ToolName,
)
from trusttrace.domain.policies import (
    validate_identifier,
    validate_non_empty_str,
    validate_utc_datetime,
)

JsonScalar: TypeAlias = str | int | bool | None
JsonSafeValue: TypeAlias = JsonScalar | list[JsonScalar] | dict[str, JsonScalar]


class EvidenceRecord(BaseModel):
    """Immutable evidence record with explicit source provenance (DATABASE.md §6.3)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    evidence_id: str
    run_id: str
    source_type: EvidenceSourceType
    source_id: str
    content_snapshot: dict[str, JsonSafeValue]
    related_step: str
    tool_name: ToolName | None = None
    verification_status: EvidenceVerificationStatus = EvidenceVerificationStatus.UNVERIFIED
    retrieved_at: datetime

    @field_validator("evidence_id", "run_id", "source_id", mode="before")
    @classmethod
    def _validate_ids(cls, value: object, info: object) -> str:
        field_name = getattr(info, "field_name", "id")
        return validate_identifier(value, field_name)

    @field_validator("related_step", mode="before")
    @classmethod
    def _validate_related_step(cls, value: object) -> str:
        return validate_non_empty_str(value, "related_step", max_length=120)

    @field_validator("retrieved_at", mode="before")
    @classmethod
    def _validate_retrieved_at(cls, value: object) -> datetime:
        return validate_utc_datetime(value, "retrieved_at")

    @model_validator(mode="after")
    def _validate_snapshot_non_empty(self) -> EvidenceRecord:
        if not self.content_snapshot:
            raise ValueError("content_snapshot cannot be empty; missing records must not be stored as evidence.")
        return self


class EvidenceReference(BaseModel):
    """Lightweight reference linking a finding or report claim to persisted evidence."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    evidence_id: str
    source_type: EvidenceSourceType
    source_id: str
    related_step: str

    @field_validator("evidence_id", "source_id", mode="before")
    @classmethod
    def _validate_ids(cls, value: object, info: object) -> str:
        field_name = getattr(info, "field_name", "id")
        return validate_identifier(value, field_name)

    @field_validator("related_step", mode="before")
    @classmethod
    def _validate_related_step(cls, value: object) -> str:
        return validate_non_empty_str(value, "related_step", max_length=120)


class ToolInput(BaseModel):
    """Validated structured invocation input for a centrally registered tool."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    tool_name: ToolName
    arguments: dict[str, JsonScalar] = Field(default_factory=dict)


class ToolOutput(BaseModel):
    """Validated structured response from a centrally registered tool."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    tool_name: ToolName
    success: bool
    record_found: bool = True
    summary: dict[str, JsonSafeValue] = Field(default_factory=dict)
    error_code: ErrorCode | None = None
    error_message: str | None = None

    @model_validator(mode="after")
    def _validate_failure_details(self) -> ToolOutput:
        if not self.success and self.error_code is None and not self.error_message:
            raise ValueError("Failed ToolOutput must include error_code or error_message.")
        return self


class ToolExecutionEvent(BaseModel):
    """Chronological, auditable record of a single tool invocation (DATABASE.md §6.4)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    execution_id: str
    run_id: str
    sequence_no: int
    tool_call_no: int
    tool_name: ToolName
    input_summary: dict[str, JsonScalar] = Field(default_factory=dict)
    output_summary: dict[str, JsonSafeValue] | None = None
    status: ToolExecutionStatus
    error_code: ErrorCode | None = None
    error_message: str | None = None
    duration_ms: int | None = None
    timestamp: datetime

    @field_validator("execution_id", "run_id", mode="before")
    @classmethod
    def _validate_ids(cls, value: object, info: object) -> str:
        field_name = getattr(info, "field_name", "id")
        return validate_identifier(value, field_name)

    @field_validator("sequence_no", "tool_call_no")
    @classmethod
    def _validate_positive_numbers(cls, value: int, info: object) -> int:
        field_name = getattr(info, "field_name", "number")
        if value < 1:
            raise ValueError(f"{field_name} must be positive (>= 1).")
        return value

    @field_validator("duration_ms")
    @classmethod
    def _validate_duration_ms(cls, value: int | None) -> int | None:
        if value is not None and value < 0:
            raise ValueError("duration_ms cannot be negative.")
        return value

    @field_validator("timestamp", mode="before")
    @classmethod
    def _validate_timestamp(cls, value: object) -> datetime:
        return validate_utc_datetime(value, "timestamp")

    @model_validator(mode="after")
    def _validate_status_invariants(self) -> ToolExecutionEvent:
        if self.status in {ToolExecutionStatus.FAILED, ToolExecutionStatus.REJECTED}:
            if self.error_code is None and not (self.error_message and self.error_message.strip()):
                raise ValueError(
                    f"ToolExecutionEvent with status {self.status.value} must include error_code or error_message."
                )
        return self
