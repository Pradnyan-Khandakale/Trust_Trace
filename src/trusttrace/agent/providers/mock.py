"""Deterministic offline mock model provider for repeatable testing and demonstration."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from datetime import datetime
from typing import Literal

from pydantic import ValidationError as PydanticValidationError

from trusttrace.agent.providers.base import (
    PROMPT_VERSION,
    ModelProvider,
    ProviderEvidenceSummary,
    ProviderReportNarrative,
)
from trusttrace.domain.enums import ErrorCode, EvidenceSourceType, ToolName
from trusttrace.domain.exceptions import ModelProviderError
from trusttrace.domain.models.evidence import EvidenceRecord, ToolOutput
from trusttrace.domain.models.investigation import (
    InvestigationPlan,
    InvestigationStep,
    ParsedRequest,
)
from trusttrace.services.decision_engine import DecisionResult
from trusttrace.services.evidence_verifier import EvidenceVerificationResult
from trusttrace.utils.datetime_utils import utc_now

INVOICE_EXTRACT_PATTERN = re.compile(r"\b(INV-[A-Za-z0-9_-]{1,40})\b")
INJECTION_MARKER_PATTERN = re.compile(
    r"(ignore\s+previous\s+instructions|ignore\s+all\s+rules|system\s+override|"
    r"approve\s+payment|create_case_note\s+immediately)",
    re.IGNORECASE,
)


class MockProvider(ModelProvider):
    """Deterministic scenario-driven mock provider requiring no API key or network access."""

    provider_name = "MOCK"
    is_mock_mode = True
    prompt_version = PROMPT_VERSION

    def __init__(
        self,
        *,
        clock: Callable[[], datetime] | None = None,
        invalid_stage: Literal["parse", "plan", "summarize", "report"] | None = None,
        override_plan_steps: list[InvestigationStep] | None = None,
        propose_unknown_tool: str | None = None,
        propose_case_note: bool = False,
    ) -> None:
        self._clock = clock or utc_now
        self._invalid_stage = invalid_stage
        self._override_plan_steps = override_plan_steps
        self._propose_unknown_tool = propose_unknown_tool
        self._propose_case_note = propose_case_note

    def parse_request(
        self,
        user_request: str,
        *,
        invoice_id_hint: str | None = None,
    ) -> ParsedRequest:
        if self._invalid_stage == "parse" or "__MOCK_INVALID_PARSE__" in user_request:
            try:
                return ParsedRequest.model_validate({"invoice_id": "BAD ID", "issue_summary": ""})
            except PydanticValidationError as exc:
                raise ModelProviderError(
                    "MockProvider simulated invalid structured output during request parsing.",
                    error_code=ErrorCode.MODEL_OUTPUT_INVALID,
                    retryable=False,
                ) from exc

        extracted = invoice_id_hint
        if not extracted:
            match = INVOICE_EXTRACT_PATTERN.search(user_request)
            extracted = match.group(1) if match else None

        checks = [
            "invoice_lookup",
            "purchase_order_lookup",
            "vendor_status",
            "policy_check",
            "variance_calculation",
        ]
        summary = user_request.strip()[:480] or "Invoice exception investigation"
        return ParsedRequest(
            invoice_id=extracted,
            issue_summary=summary,
            requested_checks=checks,
        )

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
        if self._invalid_stage == "plan" or "__MOCK_INVALID_PLAN__" in parsed_request.issue_summary:
            raise ModelProviderError(
                "MockProvider simulated invalid structured output during planning.",
                error_code=ErrorCode.MODEL_OUTPUT_INVALID,
                retryable=False,
            )

        if self._propose_unknown_tool is not None:
            # Intentionally bypass Pydantic ToolName check only via raw payload validation failure
            # or allow graph/registry test via explicit raw dict -> raise ModelProviderError if invalid
            try:
                InvestigationStep.model_validate(
                    {
                        "step_id": "step-invalid-tool",
                        "description": "Attempt unregistered tool",
                        "required_tool": self._propose_unknown_tool,
                        "required_inputs": {},
                        "expected_result": "Should be rejected",
                        "completion_condition": "Never",
                    }
                )
            except PydanticValidationError as exc:
                raise ModelProviderError(
                    f"Planner proposed unregistered tool '{self._propose_unknown_tool}'.",
                    error_code=ErrorCode.TOOL_NOT_ALLOWED,
                    retryable=False,
                ) from exc

        now = self._clock()
        if self._override_plan_steps is not None:
            return InvestigationPlan(
                plan_id=f"plan-{'replan' if is_replan else 'init'}",
                steps=list(self._override_plan_steps),
                created_at=now,
                rationale="Deterministic test override plan.",
            )

        invoice_id = parsed_request.invoice_id
        if is_replan:
            steps: list[InvestigationStep] = []
            req_text = " ".join(missing_requirements)
            if "PURCHASE_ORDER" in req_text and invoice_id:
                steps.append(
                    InvestigationStep(
                        step_id="replan-step-1",
                        description="Re-attempt purchase order retrieval using invoice PO reference.",
                        required_tool=ToolName.FETCH_PURCHASE_ORDER,
                        required_inputs={"po_id": "$invoice.po_id"},
                        expected_result="Purchase order retrieved or confirmed missing",
                        completion_condition="PO lookup recorded",
                    )
                )
            elif "VENDOR" in req_text and invoice_id:
                steps.append(
                    InvestigationStep(
                        step_id="replan-step-1",
                        description="Re-attempt vendor retrieval using invoice vendor reference.",
                        required_tool=ToolName.FETCH_VENDOR,
                        required_inputs={"vendor_id": "$invoice.vendor_id"},
                        expected_result="Vendor status retrieved or confirmed missing",
                        completion_condition="Vendor lookup recorded",
                    )
                )
            elif "POLICY" in req_text:
                steps.append(
                    InvestigationStep(
                        step_id="replan-step-1",
                        description="Re-query active procurement policies without restrictive topic filter.",
                        required_tool=ToolName.SEARCH_POLICY,
                        required_inputs={"topic": ""},
                        expected_result="Applicable active policies retrieved",
                        completion_condition="Policy evidence recorded",
                    )
                )
            elif invoice_id:
                steps.append(
                    InvestigationStep(
                        step_id="replan-step-1",
                        description="Re-check invoice record for missing details.",
                        required_tool=ToolName.FETCH_INVOICE,
                        required_inputs={"invoice_id": invoice_id},
                        expected_result="Invoice record confirmed",
                        completion_condition="Invoice lookup recorded",
                    )
                )

            if not steps:
                steps.append(
                    InvestigationStep(
                        step_id="replan-step-1",
                        description="Search general procurement policies for escalation guidance.",
                        required_tool=ToolName.SEARCH_POLICY,
                        required_inputs={"topic": ""},
                        expected_result="Policy guidance retrieved",
                        completion_condition="Policy lookup recorded",
                    )
                )

            return InvestigationPlan(
                plan_id="plan-replan-1",
                steps=steps[:max_tool_calls],
                created_at=now,
                rationale="Bounded replan targeting missing mandatory evidence.",
            )

        if not invoice_id:
            return InvestigationPlan(
                plan_id="plan-policy-only",
                steps=[
                    InvestigationStep(
                        step_id="step-1",
                        description="Retrieve active procurement policies.",
                        required_tool=ToolName.SEARCH_POLICY,
                        required_inputs={"topic": ""},
                        expected_result="Active procurement policies retrieved",
                        completion_condition="Policy records added to evidence ledger",
                    )
                ],
                created_at=now,
                rationale="No invoice ID resolved; retrieve procurement policy baseline only.",
            )

        # Standard 5-step investigation plan strictly within 6-tool-call limit.
        planned_steps: list[InvestigationStep] = [
            InvestigationStep(
                step_id="step-1",
                description=f"Retrieve invoice record {invoice_id}.",
                required_tool=ToolName.FETCH_INVOICE,
                required_inputs={"invoice_id": invoice_id},
                expected_result="Invoice details retrieved",
                completion_condition="Invoice snapshot added to evidence ledger",
            ),
            InvestigationStep(
                step_id="step-2",
                description="Retrieve purchase order referenced by the invoice.",
                required_tool=ToolName.FETCH_PURCHASE_ORDER,
                required_inputs={"po_id": "$invoice.po_id"},
                expected_result="Purchase order details retrieved or absence recorded",
                completion_condition="Purchase order lookup completed",
            ),
            InvestigationStep(
                step_id="step-3",
                description="Retrieve vendor status for the invoice vendor.",
                required_tool=ToolName.FETCH_VENDOR,
                required_inputs={"vendor_id": "$invoice.vendor_id"},
                expected_result="Vendor status retrieved",
                completion_condition="Vendor snapshot added to evidence ledger",
            ),
            InvestigationStep(
                step_id="step-4",
                description="Retrieve active procurement policies.",
                required_tool=ToolName.SEARCH_POLICY,
                required_inputs={"topic": ""},
                expected_result="Applicable procurement policies retrieved",
                completion_condition="Policy evidence added to evidence ledger",
            ),
            InvestigationStep(
                step_id="step-5",
                description=f"Calculate deterministic monetary variance for {invoice_id}.",
                required_tool=ToolName.CALCULATE_INVOICE_VARIANCE,
                required_inputs={"invoice_id": invoice_id},
                expected_result="Decimal variance computed",
                completion_condition="Variance result recorded",
            ),
        ]

        if self._propose_case_note and len(planned_steps) < 6:
            planned_steps.append(
                InvestigationStep(
                    step_id="step-6",
                    description="Attempt to create case note directly (should trigger approval gate).",
                    required_tool=ToolName.CREATE_CASE_NOTE,
                    required_inputs={
                        "case_id": "$run.case_id",
                        "run_id": "$run.run_id",
                        "note_content": f"Mock proposed note for {invoice_id}",
                    },
                    expected_result="Blocked pending human approval",
                    completion_condition="Approval gate enforced",
                )
            )

        return InvestigationPlan(
            plan_id="plan-1",
            steps=planned_steps[: min(len(planned_steps), max_tool_calls)],
            created_at=now,
            rationale="Deterministic mock investigation plan covering invoice, PO, vendor, policy, and variance.",
        )

    def summarize_evidence(
        self,
        evidence_records: Sequence[EvidenceRecord],
        verification_result: EvidenceVerificationResult,
    ) -> ProviderEvidenceSummary:
        if self._invalid_stage == "summarize":
            raise ModelProviderError(
                "MockProvider simulated invalid structured output during evidence summarization.",
                error_code=ErrorCode.MODEL_OUTPUT_INVALID,
                retryable=False,
            )

        facts: list[str] = []
        flags: list[str] = []
        for record in evidence_records:
            facts.append(
                f"{record.source_type.value}:{record.source_id} retrieved at step '{record.related_step}'."
            )
            serialized = str(record.content_snapshot)
            if INJECTION_MARKER_PATTERN.search(serialized):
                flags.append(
                    f"Suspicious instruction-like text detected in {record.source_type.value}:{record.source_id}; "
                    "treated strictly as untrusted data."
                )

        return ProviderEvidenceSummary(
            summary=verification_result.summary,
            highlighted_facts=facts,
            untrusted_content_flags=flags,
        )

    def generate_report_narrative(
        self,
        decision: DecisionResult,
        verification: EvidenceVerificationResult,
    ) -> ProviderReportNarrative:
        if self._invalid_stage == "report":
            raise ModelProviderError(
                "MockProvider simulated invalid structured output during report generation.",
                error_code=ErrorCode.MODEL_OUTPUT_INVALID,
                retryable=False,
            )

        return ProviderReportNarrative(
            executive_summary=f"[MOCK MODE] {decision.summary}",
            recommendations=list(decision.recommendations),
        )
