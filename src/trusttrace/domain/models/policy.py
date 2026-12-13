"""Procurement policy and deterministic policy evaluation domain models."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from trusttrace.domain.enums import PolicyStatus
from trusttrace.domain.policies import (
    validate_decimal_value,
    validate_identifier,
    validate_iso_date,
    validate_non_empty_str,
)


class ProcurementPolicy(BaseModel):
    """Versioned procurement policy record (DATABASE.md §5.4)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    policy_record_id: str
    policy_id: str
    policy_name: str
    policy_version: str
    policy_text: str
    effective_date: date
    status: PolicyStatus

    @field_validator("policy_record_id", "policy_id", mode="before")
    @classmethod
    def _validate_ids(cls, value: object, info: object) -> str:
        field_name = getattr(info, "field_name", "policy_id")
        return validate_identifier(value, field_name)

    @field_validator("policy_name", "policy_version", "policy_text", mode="before")
    @classmethod
    def _validate_required_text(cls, value: object, info: object) -> str:
        field_name = getattr(info, "field_name", "field")
        return validate_non_empty_str(value, field_name)

    @field_validator("effective_date", mode="before")
    @classmethod
    def _validate_effective_date(cls, value: object) -> date:
        return validate_iso_date(value, "effective_date")


class PolicyEvaluationResult(BaseModel):
    """Structured output of deterministic procurement policy evaluation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    applicable_policy_ids: list[str] = Field(default_factory=list)
    policy_versions: list[str] = Field(default_factory=list)
    tolerance_percentage: Decimal | None = None
    variance_percentage: Decimal | None = None
    within_tolerance: bool | None = None
    violation_detected: bool = False
    conflict_detected: bool = False
    missing_policy_data: bool = False
    reason: str

    @field_validator("tolerance_percentage", mode="before")
    @classmethod
    def _validate_tolerance(cls, value: object) -> Decimal | None:
        if value is None:
            return None
        return validate_decimal_value(value, "tolerance_percentage", max_value=Decimal("100"))

    @field_validator("variance_percentage", mode="before")
    @classmethod
    def _validate_variance(cls, value: object) -> Decimal | None:
        if value is None:
            return None
        return validate_decimal_value(value, "variance_percentage", allow_negative=True)

    @field_validator("reason", mode="before")
    @classmethod
    def _validate_reason(cls, value: object) -> str:
        return validate_non_empty_str(value, "reason")
