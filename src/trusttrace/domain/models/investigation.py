"""Investigation case, execution, planning, state, and report domain models."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from trusttrace.domain.enums import (
    ApplicationRole,
    ApprovalStatus,
    ErrorCode,
    InvestigationDisposition,
    InvestigationStatus,
    InvestigationStepStatus,
    ToolName,
)
from trusttrace.domain.models.evidence import (
    EvidenceRecord,
    EvidenceReference,
    JsonScalar,
    ToolExecutionEvent,
)
from trusttrace.domain.policies import (
    INVOICE_ID_PATTERN,
    TERMINAL_INVESTIGATION_STATUSES,
    validate_identifier,
    validate_investigation_transition,
    validate_non_empty_str,
    validate_utc_datetime,
)


class ActorContext(BaseModel):
    """Simulated local demonstration actor context passed to backend services (API.md §3.1)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    actor_id: str
    role: ApplicationRole
    actor_label: str

    @field_validator("actor_id", mode="before")
    @classmethod
    def _validate_actor_id(cls, value: object) -> str:
        return validate_non_empty_str(value, "actor_id", max_length=120)

    @field_validator("actor_label", mode="before")
    @classmethod
    def _validate_actor_label(cls, value: object) -> str:
        return validate_non_empty_str(value, "actor_label", max_length=120)


class InvestigationCase(BaseModel):
    """Persistent investigation case associated with one invoice (DATABASE.md §6.1)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    case_id: str
    invoice_id: str
    created_at: datetime
    created_by_role: ApplicationRole
    created_by_label: str | None = None

    @field_validator("case_id", mode="before")
    @classmethod
    def _validate_case_id(cls, value: object) -> str:
        return validate_identifier(value, "case_id")

    @field_validator("invoice_id", mode="before")
    @classmethod
    def _validate_invoice_id(cls, value: object) -> str:
        return validate_identifier(value, "invoice_id", pattern=INVOICE_ID_PATTERN)

    @field_validator("created_at", mode="before")
    @classmethod
    def _validate_created_at(cls, value: object) -> datetime:
        return validate_utc_datetime(value, "created_at")


class InvestigationRequest(BaseModel):
    """Validated user request to start an invoice exception investigation (API.md §5.1)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    invoice_id: str | None = None
    user_request: str
    actor: ActorContext | None = None
    request_id: str | None = None

    @field_validator("invoice_id", mode="before")
    @classmethod
    def _validate_invoice_id(cls, value: object) -> str | None:
        if value is None:
            return None
        if isinstance(value, str) and not value.strip():
            return None
        return validate_identifier(value, "invoice_id", pattern=INVOICE_ID_PATTERN)

    @field_validator("user_request", mode="before")
    @classmethod
    def _validate_user_request(cls, value: object) -> str:
        return validate_non_empty_str(value, "user_request", max_length=2000)

    @field_validator("request_id", mode="before")
    @classmethod
    def _validate_request_id(cls, value: object) -> str | None:
        if value is None:
            return None
        if isinstance(value, str) and not value.strip():
            return None
        return validate_identifier(value, "request_id")


class ParsedRequest(BaseModel):
    """Structured interpretation produced by the Request Parser stage."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    invoice_id: str | None = None
    issue_summary: str
    requested_checks: list[str] = Field(default_factory=list)

    @field_validator("invoice_id", mode="before")
    @classmethod
    def _validate_invoice_id(cls, value: object) -> str | None:
        if value is None:
            return None
        if isinstance(value, str) and not value.strip():
            return None
        return validate_identifier(value, "invoice_id", pattern=INVOICE_ID_PATTERN)

    @field_validator("issue_summary", mode="before")
    @classmethod
    def _validate_issue_summary(cls, value: object) -> str:
        return validate_non_empty_str(value, "issue_summary", max_length=500)


class InvestigationStep(BaseModel):
    """Single bounded step in an agent investigation plan (ARCHITECTURE.md §6.2)."""

    model_config = ConfigDict(extra="forbid")

    step_id: str
    description: str
    required_tool: ToolName
    required_inputs: dict[str, JsonScalar] = Field(default_factory=dict)
    expected_result: str
    completion_condition: str
    status: InvestigationStepStatus = InvestigationStepStatus.PENDING

    @field_validator("step_id", mode="before")
    @classmethod
    def _validate_step_id(cls, value: object) -> str:
        return validate_identifier(value, "step_id")

    @field_validator("description", "expected_result", "completion_condition", mode="before")
    @classmethod
    def _validate_text_fields(cls, value: object, info: object) -> str:
        field_name = getattr(info, "field_name", "field")
        return validate_non_empty_str(value, field_name, max_length=500)


class InvestigationPlan(BaseModel):
    """Bounded structured investigation plan containing at most 6 steps."""

    model_config = ConfigDict(extra="forbid")

    plan_id: str
    steps: list[InvestigationStep]
    created_at: datetime
    rationale: str | None = None

    @field_validator("plan_id", mode="before")
    @classmethod
    def _validate_plan_id(cls, value: object) -> str:
        return validate_identifier(value, "plan_id")

    @field_validator("created_at", mode="before")
    @classmethod
    def _validate_created_at(cls, value: object) -> datetime:
        return validate_utc_datetime(value, "created_at")

    @model_validator(mode="after")
    def _validate_step_bounds(self) -> InvestigationPlan:
        if not self.steps:
            raise ValueError("InvestigationPlan must contain at least one step.")
        if len(self.steps) > 6:
            raise ValueError("InvestigationPlan cannot exceed 6 bounded steps.")
        step_ids = [step.step_id for step in self.steps]
        if len(set(step_ids)) != len(step_ids):
            raise ValueError("InvestigationPlan step_id values must be unique.")
        return self


class InvestigationFinding(BaseModel):
    """Material investigation finding linked to one or more retrieved evidence items."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    finding_id: str
    summary: str
    evidence_ids: list[str]
    is_definitive: bool = True

    @field_validator("finding_id", mode="before")
    @classmethod
    def _validate_finding_id(cls, value: object) -> str:
        return validate_identifier(value, "finding_id")

    @field_validator("summary", mode="before")
    @classmethod
    def _validate_summary(cls, value: object) -> str:
        return validate_non_empty_str(value, "summary", max_length=1000)

    @model_validator(mode="after")
    def _validate_evidence_citations(self) -> InvestigationFinding:
        if not self.evidence_ids:
            raise ValueError("Every material InvestigationFinding must reference at least one evidence_id.")
        return self


class InvestigationReport(BaseModel):
    """Validated final investigation report separating findings from recommendations (PRD.md §7.10)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str
    case_id: str
    invoice_id: str
    disposition: InvestigationDisposition
    summary: str
    findings: list[InvestigationFinding] = Field(default_factory=list)
    evidence_references: list[EvidenceReference] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    unresolved_questions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    generated_at: datetime
    provider: str
    is_mock_mode: bool = True

    @field_validator("run_id", "case_id", mode="before")
    @classmethod
    def _validate_ids(cls, value: object, info: object) -> str:
        field_name = getattr(info, "field_name", "id")
        return validate_identifier(value, field_name)

    @field_validator("invoice_id", mode="before")
    @classmethod
    def _validate_invoice_id(cls, value: object) -> str:
        return validate_identifier(value, "invoice_id", pattern=INVOICE_ID_PATTERN)

    @field_validator("summary", "provider", mode="before")
    @classmethod
    def _validate_text(cls, value: object, info: object) -> str:
        field_name = getattr(info, "field_name", "field")
        return validate_non_empty_str(value, field_name)

    @field_validator("generated_at", mode="before")
    @classmethod
    def _validate_generated_at(cls, value: object) -> datetime:
        return validate_utc_datetime(value, "generated_at")

    @model_validator(mode="after")
    def _validate_citation_integrity(self) -> InvestigationReport:
        referenced_ids = {ref.evidence_id for ref in self.evidence_references}
        for finding in self.findings:
            for eid in finding.evidence_ids:
                if eid not in referenced_ids:
                    raise ValueError(
                        f"Finding '{finding.finding_id}' cites unknown evidence_id '{eid}' "
                        "missing from evidence_references."
                    )
        return self


class InvestigationExecution(BaseModel):
    """Application-facing projection of an investigation execution run (DATABASE.md §6.2)."""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    case_id: str
    invoice_id: str | None = None
    user_request: str
    status: InvestigationStatus = InvestigationStatus.CREATED
    disposition: InvestigationDisposition | None = None
    current_step: str | None = None
    plan: InvestigationPlan | None = None
    final_report: InvestigationReport | None = None
    tool_call_count: int = 0
    replan_count: int = 0
    last_error_code: ErrorCode | None = None
    last_error_message: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    updated_at: datetime
    completed_at: datetime | None = None

    @field_validator("run_id", "case_id", mode="before")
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

    @field_validator("user_request", mode="before")
    @classmethod
    def _validate_user_request(cls, value: object) -> str:
        return validate_non_empty_str(value, "user_request", max_length=2000)

    @field_validator("tool_call_count")
    @classmethod
    def _validate_tool_call_count(cls, value: int) -> int:
        if value < 0:
            raise ValueError("tool_call_count cannot be negative.")
        return value

    @field_validator("replan_count")
    @classmethod
    def _validate_replan_count(cls, value: int) -> int:
        if value < 0 or value > 1:
            raise ValueError("replan_count must be between 0 and 1.")
        return value

    @field_validator("created_at", "updated_at", mode="before")
    @classmethod
    def _validate_required_timestamps(cls, value: object, info: object) -> datetime:
        field_name = getattr(info, "field_name", "timestamp")
        return validate_utc_datetime(value, field_name)

    @field_validator("started_at", "completed_at", mode="before")
    @classmethod
    def _validate_optional_timestamps(cls, value: object, info: object) -> datetime | None:
        if value is None:
            return None
        field_name = getattr(info, "field_name", "timestamp")
        return validate_utc_datetime(value, field_name)

    @model_validator(mode="after")
    def _validate_execution_invariants(self) -> InvestigationExecution:
        if self.completed_at is not None and self.status not in TERMINAL_INVESTIGATION_STATUSES:
            raise ValueError(
                f"completed_at cannot be set when investigation status is {self.status.value}."
            )
        if self.final_report is not None and self.final_report.run_id != self.run_id:
            raise ValueError("final_report.run_id must match InvestigationExecution.run_id.")
        return self

    def validate_transition(self, target_status: InvestigationStatus) -> None:
        """Validate transition from current status to target_status."""
        validate_investigation_transition(self.status, target_status)


class AgentStateModel(BaseModel):
    """Typed domain validation schema for shared agent workflow state (PRD.md §7.6)."""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    case_id: str
    user_request: str
    investigation_plan: InvestigationPlan | None = None
    current_step: str | None = None
    completed_steps: list[str] = Field(default_factory=list)
    evidence_ledger: list[EvidenceRecord] = Field(default_factory=list)
    tool_trace: list[ToolExecutionEvent] = Field(default_factory=list)
    decision: InvestigationDisposition | None = None
    confidence: str | None = None
    unresolved_questions: list[str] = Field(default_factory=list)
    approval_status: ApprovalStatus | None = None
    final_report: InvestigationReport | None = None
    tool_call_count: int = 0
    retry_count: int = 0
    replan_count: int = 0

    @field_validator("run_id", "case_id", mode="before")
    @classmethod
    def _validate_ids(cls, value: object, info: object) -> str:
        field_name = getattr(info, "field_name", "id")
        return validate_identifier(value, field_name)

    @field_validator("user_request", mode="before")
    @classmethod
    def _validate_user_request(cls, value: object) -> str:
        return validate_non_empty_str(value, "user_request", max_length=2000)

    @field_validator("tool_call_count", "retry_count")
    @classmethod
    def _validate_non_negative_counts(cls, value: int, info: object) -> int:
        field_name = getattr(info, "field_name", "count")
        if value < 0:
            raise ValueError(f"{field_name} cannot be negative.")
        return value

    @field_validator("replan_count")
    @classmethod
    def _validate_replan_count(cls, value: int) -> int:
        if value < 0 or value > 1:
            raise ValueError("replan_count must be between 0 and 1.")
        return value

    @model_validator(mode="after")
    def _validate_cross_case_isolation(self) -> AgentStateModel:
        for evidence in self.evidence_ledger:
            if evidence.run_id != self.run_id:
                raise ValueError(
                    f"Evidence '{evidence.evidence_id}' belongs to run '{evidence.run_id}', "
                    f"not '{self.run_id}'."
                )
        for event in self.tool_trace:
            if event.run_id != self.run_id:
                raise ValueError(
                    f"ToolExecutionEvent '{event.execution_id}' belongs to run '{event.run_id}', "
                    f"not '{self.run_id}'."
                )
        return self
