"""Centralized tool allowlist, schema validation, budget enforcement, and audit tracing."""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime

from pydantic import BaseModel, ConfigDict, ValidationError as PydanticValidationError

from trusttrace.config.constants import DEFAULT_MAX_TOOL_CALLS, DEFAULT_MAX_TOOL_RETRIES
from trusttrace.domain.enums import (
    ErrorCode,
    ToolAccessType,
    ToolExecutionStatus,
    ToolName,
)
from trusttrace.domain.exceptions import (
    ApprovalRequiredError,
    PersistenceError,
    ToolExecutionError,
)
from trusttrace.domain.models.evidence import (
    EvidenceRecord,
    JsonScalar,
    ToolExecutionEvent,
    ToolOutput,
)
from trusttrace.domain.policies import TOOL_ACCESS_REGISTRY
from trusttrace.infrastructure.database.repositories.audit_repository import AuditRepository
from trusttrace.infrastructure.database.repositories.evidence_repository import EvidenceRepository
from trusttrace.infrastructure.database.repositories.invoice_repository import InvoiceRepository
from trusttrace.infrastructure.database.repositories.policy_repository import PolicyRepository
from trusttrace.infrastructure.database.repositories.purchase_order_repository import (
    PurchaseOrderRepository,
)
from trusttrace.infrastructure.database.repositories.vendor_repository import VendorRepository
from trusttrace.agent.tools.case_note_tools import CreateCaseNoteArgs, create_case_note
from trusttrace.agent.tools.invoice_tools import (
    CalculateInvoiceVarianceArgs,
    FetchInvoiceArgs,
    calculate_invoice_variance,
    fetch_invoice,
)
from trusttrace.agent.tools.policy_tools import SearchPolicyArgs, search_policy
from trusttrace.agent.tools.purchase_order_tools import (
    FetchPurchaseOrderArgs,
    fetch_purchase_order,
)
from trusttrace.agent.tools.vendor_tools import FetchVendorArgs, fetch_vendor
from trusttrace.utils.datetime_utils import utc_now
from trusttrace.utils.identifiers import generate_uuid


@dataclass(frozen=True)
class RegisteredTool:
    """Metadata and handler for a single centrally allowlisted tool."""

    tool_name: ToolName
    access_type: ToolAccessType
    requires_approval: bool
    input_schema: type[BaseModel]
    description: str
    handler: Callable[..., tuple[ToolOutput, list[EvidenceRecord]]]


class ToolInvocationResult(BaseModel):
    """Structured outcome returned by ToolRegistry.execute_tool."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    tool_output: ToolOutput
    tool_events: list[ToolExecutionEvent]
    evidence_records: list[EvidenceRecord]
    calls_consumed: int
    retries_used: int
    approval_required: bool = False
    lookup_failed: bool = False


def _sanitize_input_summary(raw_arguments: Mapping[str, object]) -> dict[str, JsonScalar]:
    """Convert raw tool arguments into a JSON-scalar summary safe for audit logs."""
    summary: dict[str, JsonScalar] = {}
    for key, val in raw_arguments.items():
        if isinstance(val, (str, int, bool)) or val is None:
            summary[str(key)] = val
        else:
            summary[str(key)] = str(val)
    return summary


class ToolRegistry:
    """Central registry enforcing allowlisting, schemas, retries, and tool-call limits."""

    def __init__(
        self,
        *,
        invoice_repo: InvoiceRepository,
        po_repo: PurchaseOrderRepository,
        vendor_repo: VendorRepository,
        policy_repo: PolicyRepository,
        audit_repo: AuditRepository | None = None,
        evidence_repo: EvidenceRepository | None = None,
        clock: Callable[[], datetime] | None = None,
        max_tool_calls: int = DEFAULT_MAX_TOOL_CALLS,
        max_tool_retries: int = DEFAULT_MAX_TOOL_RETRIES,
    ) -> None:
        self._invoice_repo = invoice_repo
        self._po_repo = po_repo
        self._vendor_repo = vendor_repo
        self._policy_repo = policy_repo
        self._audit_repo = audit_repo
        self._evidence_repo = evidence_repo
        self._clock = clock or utc_now
        self._max_tool_calls = max_tool_calls
        self._max_tool_retries = max_tool_retries
        self._tools: dict[ToolName, RegisteredTool] = self._build_registry()

    def _build_registry(self) -> dict[ToolName, RegisteredTool]:
        return {
            ToolName.FETCH_INVOICE: RegisteredTool(
                tool_name=ToolName.FETCH_INVOICE,
                access_type=TOOL_ACCESS_REGISTRY[ToolName.FETCH_INVOICE],
                requires_approval=False,
                input_schema=FetchInvoiceArgs,
                description="Retrieve synthetic invoice record by invoice_id (read-only).",
                handler=lambda args, run_id, related_step, retrieved_at: fetch_invoice(
                    args,
                    invoice_repo=self._invoice_repo,
                    run_id=run_id,
                    related_step=related_step,
                    retrieved_at=retrieved_at,
                ),
            ),
            ToolName.FETCH_PURCHASE_ORDER: RegisteredTool(
                tool_name=ToolName.FETCH_PURCHASE_ORDER,
                access_type=TOOL_ACCESS_REGISTRY[ToolName.FETCH_PURCHASE_ORDER],
                requires_approval=False,
                input_schema=FetchPurchaseOrderArgs,
                description="Retrieve synthetic purchase order by po_id (read-only).",
                handler=lambda args, run_id, related_step, retrieved_at: fetch_purchase_order(
                    args,
                    po_repo=self._po_repo,
                    run_id=run_id,
                    related_step=related_step,
                    retrieved_at=retrieved_at,
                ),
            ),
            ToolName.FETCH_VENDOR: RegisteredTool(
                tool_name=ToolName.FETCH_VENDOR,
                access_type=TOOL_ACCESS_REGISTRY[ToolName.FETCH_VENDOR],
                requires_approval=False,
                input_schema=FetchVendorArgs,
                description="Retrieve vendor status and risk metadata by vendor_id (read-only).",
                handler=lambda args, run_id, related_step, retrieved_at: fetch_vendor(
                    args,
                    vendor_repo=self._vendor_repo,
                    run_id=run_id,
                    related_step=related_step,
                    retrieved_at=retrieved_at,
                ),
            ),
            ToolName.SEARCH_POLICY: RegisteredTool(
                tool_name=ToolName.SEARCH_POLICY,
                access_type=TOOL_ACCESS_REGISTRY[ToolName.SEARCH_POLICY],
                requires_approval=False,
                input_schema=SearchPolicyArgs,
                description="Search active procurement policies by topic (read-only).",
                handler=lambda args, run_id, related_step, retrieved_at: search_policy(
                    args,
                    policy_repo=self._policy_repo,
                    run_id=run_id,
                    related_step=related_step,
                    retrieved_at=retrieved_at,
                ),
            ),
            ToolName.CALCULATE_INVOICE_VARIANCE: RegisteredTool(
                tool_name=ToolName.CALCULATE_INVOICE_VARIANCE,
                access_type=TOOL_ACCESS_REGISTRY[ToolName.CALCULATE_INVOICE_VARIANCE],
                requires_approval=False,
                input_schema=CalculateInvoiceVarianceArgs,
                description="Calculate Decimal variance between an invoice and its PO (read-only).",
                handler=lambda args, run_id, related_step, retrieved_at: calculate_invoice_variance(
                    args,
                    invoice_repo=self._invoice_repo,
                    po_repo=self._po_repo,
                    run_id=run_id,
                    related_step=related_step,
                    retrieved_at=retrieved_at,
                ),
            ),
            ToolName.CREATE_CASE_NOTE: RegisteredTool(
                tool_name=ToolName.CREATE_CASE_NOTE,
                access_type=TOOL_ACCESS_REGISTRY[ToolName.CREATE_CASE_NOTE],
                requires_approval=True,
                input_schema=CreateCaseNoteArgs,
                description="Create an internal case note (approval-gated write; requires human approval).",
                handler=lambda args, run_id, related_step, retrieved_at: (
                    create_case_note(args),
                    [],
                ),
            ),
        }

    def list_tools(self) -> list[RegisteredTool]:
        """Return all registered tools in canonical order."""
        return list(self._tools.values())

    def list_tool_names(self, *, read_only_only: bool = False) -> list[str]:
        """Return registered tool names, optionally filtered to read-only tools."""
        return [
            t.tool_name.value
            for t in self._tools.values()
            if not read_only_only or t.access_type == ToolAccessType.READ_ONLY
        ]

    def get_tool(self, tool_name: str | ToolName) -> RegisteredTool:
        """Resolve an approved tool by name or raise ToolExecutionError(TOOL_NOT_ALLOWED)."""
        try:
            enum_name = tool_name if isinstance(tool_name, ToolName) else ToolName(tool_name)
        except ValueError as exc:
            raise ToolExecutionError(
                f"Tool '{tool_name}' is not in the approved tool registry.",
                error_code=ErrorCode.TOOL_NOT_ALLOWED,
                retryable=False,
                details={"tool_name": str(tool_name)},
            ) from exc
        if enum_name not in self._tools:
            raise ToolExecutionError(
                f"Tool '{enum_name.value}' is not registered.",
                error_code=ErrorCode.TOOL_NOT_ALLOWED,
                retryable=False,
            )
        return self._tools[enum_name]

    def _persist_event_if_enabled(self, event: ToolExecutionEvent, persist_audit: bool) -> None:
        if persist_audit and self._audit_repo is not None:
            self._audit_repo.record_tool_event(event)

    def _persist_evidence_if_enabled(
        self,
        records: list[EvidenceRecord],
        persist_evidence: bool,
    ) -> None:
        if not persist_evidence or self._evidence_repo is None:
            return
        for record in records:
            existing = self._evidence_repo.list_by_run(
                record.run_id,
                source_type=record.source_type,
                page=1,
                page_size=100,
            ).items
            if any(e.source_id == record.source_id for e in existing):
                continue
            self._evidence_repo.create(record, validate_source_exists=True)

    def execute_tool(
        self,
        tool_name: str | ToolName,
        raw_arguments: Mapping[str, object],
        *,
        run_id: str,
        case_id: str,
        related_step: str,
        current_tool_call_count: int,
        next_sequence_no: int,
        persist_audit: bool = False,
        persist_evidence: bool = False,
    ) -> ToolInvocationResult:
        """Validate, authorize, budget-check, execute, and audit a tool invocation."""
        del case_id  # Reserved for explicit run/case context verification.
        input_summary = _sanitize_input_summary(raw_arguments)
        seq_no = next_sequence_no

        try:
            registered = self.get_tool(tool_name)
        except ToolExecutionError as exc:
            return ToolInvocationResult(
                tool_output=ToolOutput(
                    tool_name=ToolName.FETCH_INVOICE,
                    success=False,
                    record_found=False,
                    summary={"requested_tool": str(tool_name)},
                    error_code=exc.error_code,
                    error_message=exc.message,
                ),
                tool_events=[],
                evidence_records=[],
                calls_consumed=0,
                retries_used=0,
            )

        if current_tool_call_count >= self._max_tool_calls:
            event = ToolExecutionEvent(
                execution_id=generate_uuid(),
                run_id=run_id,
                sequence_no=seq_no,
                tool_call_no=max(1, current_tool_call_count),
                tool_name=registered.tool_name,
                input_summary=input_summary,
                status=ToolExecutionStatus.REJECTED,
                error_code=ErrorCode.RATE_LIMIT_EXCEEDED,
                error_message=(
                    f"Tool call budget exhausted ({current_tool_call_count}/{self._max_tool_calls})."
                ),
                duration_ms=0,
                timestamp=self._clock(),
            )
            self._persist_event_if_enabled(event, persist_audit)
            return ToolInvocationResult(
                tool_output=ToolOutput(
                    tool_name=registered.tool_name,
                    success=False,
                    record_found=False,
                    summary=input_summary,
                    error_code=ErrorCode.RATE_LIMIT_EXCEEDED,
                    error_message=event.error_message,
                ),
                tool_events=[event],
                evidence_records=[],
                calls_consumed=0,
                retries_used=0,
            )

        # Validate arguments strictly before execution; invalid arguments are never retried.
        try:
            validated_args = registered.input_schema.model_validate(dict(raw_arguments))
        except PydanticValidationError as exc:
            err_msg = f"Invalid arguments for '{registered.tool_name.value}': {exc.errors()[0]['msg']}"
            event = ToolExecutionEvent(
                execution_id=generate_uuid(),
                run_id=run_id,
                sequence_no=seq_no,
                tool_call_no=current_tool_call_count + 1,
                tool_name=registered.tool_name,
                input_summary=input_summary,
                status=ToolExecutionStatus.REJECTED,
                error_code=ErrorCode.VALIDATION_ERROR,
                error_message=err_msg,
                duration_ms=0,
                timestamp=self._clock(),
            )
            self._persist_event_if_enabled(event, persist_audit)
            return ToolInvocationResult(
                tool_output=ToolOutput(
                    tool_name=registered.tool_name,
                    success=False,
                    record_found=False,
                    summary=input_summary,
                    error_code=ErrorCode.VALIDATION_ERROR,
                    error_message=err_msg,
                ),
                tool_events=[event],
                evidence_records=[],
                calls_consumed=0,
                retries_used=0,
            )

        # Enforce human-approval gate on write tools before invoking handler.
        if registered.requires_approval or registered.access_type == ToolAccessType.APPROVAL_GATED_WRITE:
            msg = (
                f"Tool '{registered.tool_name.value}' requires explicit human approval "
                "and cannot execute autonomously."
            )
            event = ToolExecutionEvent(
                execution_id=generate_uuid(),
                run_id=run_id,
                sequence_no=seq_no,
                tool_call_no=current_tool_call_count + 1,
                tool_name=registered.tool_name,
                input_summary=input_summary,
                status=ToolExecutionStatus.REJECTED,
                error_code=ErrorCode.APPROVAL_REQUIRED,
                error_message=msg,
                duration_ms=0,
                timestamp=self._clock(),
            )
            self._persist_event_if_enabled(event, persist_audit)
            return ToolInvocationResult(
                tool_output=ToolOutput(
                    tool_name=registered.tool_name,
                    success=False,
                    record_found=False,
                    summary=input_summary,
                    error_code=ErrorCode.APPROVAL_REQUIRED,
                    error_message=msg,
                ),
                tool_events=[event],
                evidence_records=[],
                calls_consumed=0,
                retries_used=0,
                approval_required=True,
            )

        # Execute read-only tool with bounded retry for transient failures only.
        events: list[ToolExecutionEvent] = []
        calls_consumed = 0
        retries_used = 0
        remaining_budget = self._max_tool_calls - current_tool_call_count
        max_attempts = min(1 + self._max_tool_retries, remaining_budget)

        for attempt in range(max_attempts):
            calls_consumed += 1
            call_no = current_tool_call_count + calls_consumed
            start_ns = time.monotonic_ns()
            try:
                tool_output, evidence_records = registered.handler(
                    validated_args,
                    run_id,
                    related_step,
                    self._clock(),
                )
                duration_ms = max(0, (time.monotonic_ns() - start_ns) // 1_000_000)
                status = (
                    ToolExecutionStatus.SUCCEEDED
                    if tool_output.success
                    else ToolExecutionStatus.FAILED
                )
                event = ToolExecutionEvent(
                    execution_id=generate_uuid(),
                    run_id=run_id,
                    sequence_no=seq_no,
                    tool_call_no=call_no,
                    tool_name=registered.tool_name,
                    input_summary=input_summary,
                    output_summary=tool_output.summary,
                    status=status,
                    error_code=tool_output.error_code,
                    error_message=tool_output.error_message,
                    duration_ms=duration_ms,
                    timestamp=self._clock(),
                )
                self._persist_event_if_enabled(event, persist_audit)
                self._persist_evidence_if_enabled(evidence_records, persist_evidence)
                events.append(event)
                return ToolInvocationResult(
                    tool_output=tool_output,
                    tool_events=events,
                    evidence_records=evidence_records,
                    calls_consumed=calls_consumed,
                    retries_used=retries_used,
                )
            except ApprovalRequiredError as exc:
                duration_ms = max(0, (time.monotonic_ns() - start_ns) // 1_000_000)
                event = ToolExecutionEvent(
                    execution_id=generate_uuid(),
                    run_id=run_id,
                    sequence_no=seq_no,
                    tool_call_no=call_no,
                    tool_name=registered.tool_name,
                    input_summary=input_summary,
                    status=ToolExecutionStatus.REJECTED,
                    error_code=ErrorCode.APPROVAL_REQUIRED,
                    error_message=exc.message,
                    duration_ms=duration_ms,
                    timestamp=self._clock(),
                )
                self._persist_event_if_enabled(event, persist_audit)
                events.append(event)
                return ToolInvocationResult(
                    tool_output=ToolOutput(
                        tool_name=registered.tool_name,
                        success=False,
                        record_found=False,
                        summary=input_summary,
                        error_code=ErrorCode.APPROVAL_REQUIRED,
                        error_message=exc.message,
                    ),
                    tool_events=events,
                    evidence_records=[],
                    calls_consumed=calls_consumed,
                    retries_used=retries_used,
                    approval_required=True,
                )
            except (ToolExecutionError, PersistenceError) as exc:
                duration_ms = max(0, (time.monotonic_ns() - start_ns) // 1_000_000)
                event = ToolExecutionEvent(
                    execution_id=generate_uuid(),
                    run_id=run_id,
                    sequence_no=seq_no,
                    tool_call_no=call_no,
                    tool_name=registered.tool_name,
                    input_summary=input_summary,
                    status=ToolExecutionStatus.FAILED,
                    error_code=exc.error_code,
                    error_message=exc.message,
                    duration_ms=duration_ms,
                    timestamp=self._clock(),
                )
                self._persist_event_if_enabled(event, persist_audit)
                events.append(event)
                seq_no += 1
                if exc.retryable and attempt + 1 < max_attempts:
                    retries_used += 1
                    continue
                return ToolInvocationResult(
                    tool_output=ToolOutput(
                        tool_name=registered.tool_name,
                        success=False,
                        record_found=False,
                        summary=input_summary,
                        error_code=exc.error_code,
                        error_message=exc.message,
                    ),
                    tool_events=events,
                    evidence_records=[],
                    calls_consumed=calls_consumed,
                    retries_used=retries_used,
                    lookup_failed=True,
                )

        raise ToolExecutionError("Tool invocation exhausted attempts unexpectedly.")
