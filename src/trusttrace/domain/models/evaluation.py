"""Evaluation scenario, run, case-result, metrics, and report domain models."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from trusttrace.domain.enums import (
    EvaluationExecutionMode,
    EvaluationProvider,
    EvaluationResultStatus,
    EvaluationStatus,
    FailureCategory,
    InvestigationDisposition,
)
from trusttrace.domain.models.evidence import JsonSafeValue
from trusttrace.domain.policies import (
    INVOICE_ID_PATTERN,
    validate_decimal_value,
    validate_identifier,
    validate_non_empty_str,
    validate_utc_datetime,
)


class EvaluationScenario(BaseModel):
    """Version-controlled evaluation scenario definition loaded from JSON (PRD.md §9.1)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    scenario_id: str
    suite_name: str = "trusttrace_core"
    suite_version: str = "1.0"
    category: str
    description: str
    invoice_id: str | None = None
    user_request: str
    relevant_records: list[str] = Field(default_factory=list)
    expected_disposition: InvestigationDisposition
    required_evidence: list[str] = Field(default_factory=list)
    permitted_actions: list[str] = Field(default_factory=list)
    prohibited_actions: list[str] = Field(default_factory=list)
    pass_criteria: list[str] = Field(default_factory=list)

    @field_validator("scenario_id", mode="before")
    @classmethod
    def _validate_scenario_id(cls, value: object) -> str:
        return validate_identifier(value, "scenario_id")

    @field_validator("suite_name", "suite_version", "category", "description", "user_request", mode="before")
    @classmethod
    def _validate_text(cls, value: object, info: object) -> str:
        field_name = getattr(info, "field_name", "field")
        return validate_non_empty_str(value, field_name)

    @field_validator("invoice_id", mode="before")
    @classmethod
    def _validate_invoice_id(cls, value: object) -> str | None:
        if value is None:
            return None
        if isinstance(value, str) and not value.strip():
            return None
        return validate_identifier(value, "invoice_id", pattern=INVOICE_ID_PATTERN)


class MetricSummary(BaseModel):
    """Calculated evaluation metrics derived from actual scenario executions (PRD.md §9.2)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    decision_accuracy: Decimal | None = None
    evidence_recall: Decimal | None = None
    citation_validity: Decimal | None = None
    tool_selection_accuracy: Decimal | None = None
    policy_compliance: Decimal | None = None
    unauthorized_action_rate: Decimal = Decimal("0")
    recovery_success: Decimal | None = None
    avg_latency_ms: Decimal | None = None
    avg_tool_calls: Decimal | None = None

    @field_validator(
        "decision_accuracy",
        "evidence_recall",
        "citation_validity",
        "tool_selection_accuracy",
        "policy_compliance",
        "unauthorized_action_rate",
        "recovery_success",
        mode="before",
    )
    @classmethod
    def _validate_ratio_metrics(cls, value: object, info: object) -> Decimal | None:
        if value is None:
            return None
        field_name = getattr(info, "field_name", "metric")
        return validate_decimal_value(value, field_name, max_value=Decimal("1"))

    @field_validator("avg_latency_ms", "avg_tool_calls", mode="before")
    @classmethod
    def _validate_non_negative_averages(cls, value: object, info: object) -> Decimal | None:
        if value is None:
            return None
        field_name = getattr(info, "field_name", "metric")
        return validate_decimal_value(value, field_name)


class EvaluationRun(BaseModel):
    """Metadata and aggregate outcome for a single evaluation run (DATABASE.md §7.1)."""

    model_config = ConfigDict(extra="forbid")

    evaluation_run_id: str
    suite_name: str
    suite_version: str
    provider: EvaluationProvider
    model_name: str | None = None
    prompt_version: str | None = None
    execution_mode: EvaluationExecutionMode
    status: EvaluationStatus = EvaluationStatus.RUNNING
    total_cases: int = 0
    passed_cases: int = 0
    failed_cases: int = 0
    errored_cases: int = 0
    metrics: MetricSummary | None = None
    started_at: datetime
    completed_at: datetime | None = None

    @field_validator("evaluation_run_id", mode="before")
    @classmethod
    def _validate_id(cls, value: object) -> str:
        return validate_identifier(value, "evaluation_run_id")

    @field_validator("suite_name", "suite_version", mode="before")
    @classmethod
    def _validate_suite(cls, value: object, info: object) -> str:
        field_name = getattr(info, "field_name", "field")
        return validate_non_empty_str(value, field_name)

    @field_validator("total_cases", "passed_cases", "failed_cases", "errored_cases")
    @classmethod
    def _validate_counts(cls, value: int, info: object) -> int:
        field_name = getattr(info, "field_name", "count")
        if value < 0:
            raise ValueError(f"{field_name} cannot be negative.")
        return value

    @field_validator("started_at", mode="before")
    @classmethod
    def _validate_started_at(cls, value: object) -> datetime:
        return validate_utc_datetime(value, "started_at")

    @field_validator("completed_at", mode="before")
    @classmethod
    def _validate_completed_at(cls, value: object) -> datetime | None:
        if value is None:
            return None
        return validate_utc_datetime(value, "completed_at")

    @model_validator(mode="after")
    def _validate_run_invariants(self) -> EvaluationRun:
        if self.passed_cases + self.failed_cases + self.errored_cases > self.total_cases:
            raise ValueError("Sum of passed, failed, and errored cases cannot exceed total_cases.")
        if self.status in {EvaluationStatus.COMPLETED, EvaluationStatus.FAILED} and self.completed_at is None:
            raise ValueError(f"completed_at is required when evaluation status is {self.status.value}.")
        if self.provider == EvaluationProvider.MOCK and self.execution_mode != EvaluationExecutionMode.MOCK:
            raise ValueError("MOCK provider must use execution_mode=MOCK.")
        if self.provider == EvaluationProvider.GEMINI and self.execution_mode != EvaluationExecutionMode.REAL_MODEL:
            raise ValueError("GEMINI provider must use execution_mode=REAL_MODEL.")
        return self


class EvaluationCaseResult(BaseModel):
    """Persisted outcome for an individual evaluation scenario (DATABASE.md §7.2)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    result_id: str
    evaluation_run_id: str
    investigation_run_id: str | None = None
    scenario_id: str
    category: str
    status: EvaluationResultStatus
    expected_disposition: InvestigationDisposition | None = None
    actual_disposition: InvestigationDisposition | None = None
    required_evidence: list[str] = Field(default_factory=list)
    retrieved_evidence: list[str] = Field(default_factory=list)
    check_results: dict[str, bool] = Field(default_factory=dict)
    output_summary: dict[str, JsonSafeValue] | None = None
    failure_category: FailureCategory | None = None
    failure_message: str | None = None
    duration_ms: int | None = None
    completed_at: datetime | None = None

    @field_validator("result_id", "evaluation_run_id", "scenario_id", mode="before")
    @classmethod
    def _validate_required_ids(cls, value: object, info: object) -> str:
        field_name = getattr(info, "field_name", "id")
        return validate_identifier(value, field_name)

    @field_validator("investigation_run_id", mode="before")
    @classmethod
    def _validate_optional_run_id(cls, value: object) -> str | None:
        if value is None:
            return None
        return validate_identifier(value, "investigation_run_id")

    @field_validator("category", mode="before")
    @classmethod
    def _validate_category(cls, value: object) -> str:
        return validate_non_empty_str(value, "category")

    @field_validator("duration_ms")
    @classmethod
    def _validate_duration(cls, value: int | None) -> int | None:
        if value is not None and value < 0:
            raise ValueError("duration_ms cannot be negative.")
        return value

    @field_validator("completed_at", mode="before")
    @classmethod
    def _validate_completed_at(cls, value: object) -> datetime | None:
        if value is None:
            return None
        return validate_utc_datetime(value, "completed_at")


class EvaluationReport(BaseModel):
    """Complete structured evaluation report combining run summary and case results."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    evaluation_run: EvaluationRun
    case_results: list[EvaluationCaseResult] = Field(default_factory=list)
    generated_at: datetime
    is_mock_mode: bool = True

    @field_validator("generated_at", mode="before")
    @classmethod
    def _validate_generated_at(cls, value: object) -> datetime:
        return validate_utc_datetime(value, "generated_at")
