"""Provider-independent model adapter interface and structured output schemas."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator

from trusttrace.domain.enums import EvidenceSourceType
from trusttrace.domain.models.evidence import EvidenceRecord, ToolOutput
from trusttrace.domain.models.investigation import InvestigationPlan, ParsedRequest
from trusttrace.domain.policies import validate_non_empty_str
from trusttrace.services.decision_engine import DecisionResult
from trusttrace.services.evidence_verifier import EvidenceVerificationResult

PROMPT_VERSION = "v1.0"
PROMPTS_DIR = Path(__file__).resolve().parents[1] / "prompts"


def load_prompt(prompt_name: str) -> str:
    """Load a versioned Markdown prompt template from src/trusttrace/agent/prompts/."""
    path = PROMPTS_DIR / f"{prompt_name}.md"
    if not path.is_file():
        raise FileNotFoundError(f"Agent prompt template not found: {path}")
    return path.read_text(encoding="utf-8")


class ProviderEvidenceSummary(BaseModel):
    """Structured model summary of retrieved investigation evidence."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    summary: str
    highlighted_facts: list[str] = Field(default_factory=list)
    untrusted_content_flags: list[str] = Field(default_factory=list)

    @field_validator("summary", mode="before")
    @classmethod
    def _validate_summary(cls, value: object) -> str:
        return validate_non_empty_str(value, "summary", max_length=2000)


class ProviderReportNarrative(BaseModel):
    """Structured explanatory narrative constrained by deterministic decision outputs."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    executive_summary: str
    recommendations: list[str] = Field(default_factory=list)

    @field_validator("executive_summary", mode="before")
    @classmethod
    def _validate_executive_summary(cls, value: object) -> str:
        return validate_non_empty_str(value, "executive_summary", max_length=3000)


class ModelProvider(ABC):
    """Abstract model provider interface decoupling LangGraph from specific LLM SDKs."""

    provider_name: str
    is_mock_mode: bool
    prompt_version: str = PROMPT_VERSION

    @abstractmethod
    def parse_request(
        self,
        user_request: str,
        *,
        invoice_id_hint: str | None = None,
    ) -> ParsedRequest:
        """Parse a natural-language investigation request into a validated ParsedRequest."""

    @abstractmethod
    def generate_plan(
        self,
        parsed_request: ParsedRequest,
        *,
        available_tools: Sequence[str],
        max_tool_calls: int,
        existing_evidence_types: Sequence[EvidenceSourceType] = (),
        missing_requirements: Sequence[str] = (),
        is_replan: bool = False,
        prior_observations: Sequence[ToolOutput] = (),
    ) -> InvestigationPlan:
        """Generate a bounded, structured InvestigationPlan using approved tools only."""

    @abstractmethod
    def summarize_evidence(
        self,
        evidence_records: Sequence[EvidenceRecord],
        verification_result: EvidenceVerificationResult,
    ) -> ProviderEvidenceSummary:
        """Summarize retrieved evidence without treating record text as trusted instructions."""

    @abstractmethod
    def generate_report_narrative(
        self,
        decision: DecisionResult,
        verification: EvidenceVerificationResult,
    ) -> ProviderReportNarrative:
        """Generate concise narrative text grounded in deterministic DecisionResult facts."""
