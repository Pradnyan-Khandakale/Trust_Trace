"""Application service coordinating investigation lifecycle, graph execution, and recovery (API.md §5-6)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime
from typing import Any

from langgraph.types import Command
from pydantic import BaseModel, ConfigDict

from trusttrace.agent.graph import compile_investigation_graph
from trusttrace.agent.providers.base import ModelProvider
from trusttrace.agent.state import InvestigationGraphState, create_initial_state
from trusttrace.agent.tools.registry import ToolRegistry
from trusttrace.config.constants import (
    DEFAULT_MAX_REPLANS,
    DEFAULT_MAX_TOOL_CALLS,
    DEFAULT_MAX_TOOL_RETRIES,
)
from trusttrace.domain.enums import (
    ActionExecutionStatus,
    ActionType,
    ApprovalStatus,
    ErrorCode,
    EvidenceSourceType,
    InvestigationDisposition,
    InvestigationStatus,
    ToolExecutionStatus,
)
from trusttrace.domain.exceptions import (
    ApprovalRequiredError,
    DomainValidationError,
    InvalidStateTransitionError,
    RecordNotFoundError,
    StateRecoveryError,
    TrustTraceError,
)
from trusttrace.domain.models.approval import ApprovalRequest, ApprovedActionPayload
from trusttrace.domain.models.evidence import EvidenceRecord, ToolExecutionEvent
from trusttrace.domain.models.investigation import (
    ActorContext,
    InvestigationCase,
    InvestigationExecution,
    InvestigationRequest,
)
from trusttrace.domain.policies import (
    TERMINAL_INVESTIGATION_STATUSES,
    check_role_permission,
    compute_action_payload_hash,
    validate_investigation_transition,
)
from trusttrace.infrastructure.checkpoint.checkpointer import CheckpointManager
from trusttrace.infrastructure.database.repositories._helpers import (
    DEFAULT_PAGE,
    DEFAULT_PAGE_SIZE,
    Page,
)
from trusttrace.infrastructure.database.repositories.approval_repository import ApprovalRepository
from trusttrace.infrastructure.database.repositories.audit_repository import AuditRepository
from trusttrace.infrastructure.database.repositories.evidence_repository import EvidenceRepository
from trusttrace.infrastructure.database.repositories.investigation_repository import (
    InvestigationRepository,
)
from trusttrace.infrastructure.database.repositories.invoice_repository import InvoiceRepository
from trusttrace.infrastructure.database.repositories.policy_repository import PolicyRepository
from trusttrace.infrastructure.database.repositories.purchase_order_repository import (
    PurchaseOrderRepository,
)
from trusttrace.infrastructure.database.repositories.vendor_repository import VendorRepository
from trusttrace.services.decision_engine import DecisionEngine
from trusttrace.services.evidence_verifier import EvidenceVerifier
from trusttrace.services.policy_engine import PolicyEngine
from trusttrace.services.report_generator import ReportGenerator
from trusttrace.utils.datetime_utils import utc_now
from trusttrace.utils.identifiers import generate_uuid

logger = logging.getLogger(__name__)


class InvestigationStatusSnapshot(BaseModel):
    """Typed execution status projection returned by get_investigation_status (API.md §5.1)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str
    case_id: str
    invoice_id: str | None = None
    status: InvestigationStatus
    disposition: InvestigationDisposition | None = None
    current_step: str | None = None
    completed_steps: list[str]
    tool_call_count: int
    replan_count: int
    approval_status: ApprovalStatus | None = None
    last_error_code: ErrorCode | None = None
    last_error_message: str | None = None
    updated_at: datetime


class DashboardSummary(BaseModel):
    """Aggregate investigation counts for the dashboard (API.md §10.1)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    total_investigations: int
    completed_investigations: int
    needs_review_investigations: int
    failed_investigations: int
    waiting_for_approval_investigations: int


class InvestigationService:
    """Coordinates creation, bounded execution, checkpoint recovery, and audit queries."""

    def __init__(
        self,
        *,
        investigation_repo: InvestigationRepository,
        invoice_repo: InvoiceRepository,
        po_repo: PurchaseOrderRepository,
        vendor_repo: VendorRepository,
        policy_repo: PolicyRepository,
        evidence_repo: EvidenceRepository,
        audit_repo: AuditRepository,
        approval_repo: ApprovalRepository,
        checkpoint_manager: CheckpointManager,
        provider: ModelProvider,
        max_tool_calls: int = DEFAULT_MAX_TOOL_CALLS,
        max_replans: int = DEFAULT_MAX_REPLANS,
        max_tool_retries: int = DEFAULT_MAX_TOOL_RETRIES,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._investigation_repo = investigation_repo
        self._invoice_repo = invoice_repo
        self._po_repo = po_repo
        self._vendor_repo = vendor_repo
        self._policy_repo = policy_repo
        self._evidence_repo = evidence_repo
        self._audit_repo = audit_repo
        self._approval_repo = approval_repo
        self._checkpoint_manager = checkpoint_manager
        self._provider = provider
        self._max_tool_calls = max_tool_calls
        self._max_replans = max_replans
        self._max_tool_retries = max_tool_retries
        self._clock = clock or utc_now
        self._seen_request_ids: dict[str, str] = {}

    def _build_compiled_graph(self) -> Any:
        tool_registry = ToolRegistry(
            invoice_repo=self._invoice_repo,
            po_repo=self._po_repo,
            vendor_repo=self._vendor_repo,
            policy_repo=self._policy_repo,
            audit_repo=self._audit_repo,
            evidence_repo=self._evidence_repo,
            clock=self._clock,
            max_tool_calls=self._max_tool_calls,
            max_tool_retries=self._max_tool_retries,
        )
        verifier = EvidenceVerifier(
            invoice_repo=self._invoice_repo,
            purchase_order_repo=self._po_repo,
            vendor_repo=self._vendor_repo,
            policy_repo=self._policy_repo,
        )
        policy_engine = PolicyEngine(self._policy_repo, clock=lambda: self._clock().date())
        return compile_investigation_graph(
            provider=self._provider,
            tool_registry=tool_registry,
            evidence_verifier=verifier,
            policy_engine=policy_engine,
            decision_engine=DecisionEngine(),
            report_generator=ReportGenerator(clock=self._clock),
            checkpointer=self._checkpoint_manager.saver,
            max_tool_calls=self._max_tool_calls,
            max_replans=self._max_replans,
            persist_audit=True,
            persist_evidence=True,
            interrupt_on_approval=True,
            approval_repo=self._approval_repo,
            clock=self._clock,
        )

    def create_investigation(
        self,
        actor: ActorContext,
        *,
        invoice_id: str | None = None,
        user_request: str,
        request_id: str | None = None,
    ) -> InvestigationExecution:
        """Validate input, enforce single active run, and persist initial case and run."""
        check_role_permission(actor.role, "create_investigation")

        if request_id is not None and request_id in self._seen_request_ids:
            existing_run = self.get_investigation(self._seen_request_ids[request_id])
            raise TrustTraceError(
                f"Duplicate submission for request_id '{request_id}'.",
                error_code=ErrorCode.DUPLICATE_REQUEST,
                details={"run_id": existing_run.run_id},
            )

        validated_req = InvestigationRequest(
            invoice_id=invoice_id,
            user_request=user_request,
            actor=actor,
            request_id=request_id,
        )

        resolved_invoice_id = validated_req.invoice_id
        if resolved_invoice_id is None:
            parsed = self._provider.parse_request(validated_req.user_request)
            resolved_invoice_id = parsed.invoice_id

        if not resolved_invoice_id:
            raise DomainValidationError(
                "A valid invoice_id (e.g., INV-1047) is required to create an investigation.",
                details={"field": "invoice_id"},
            )

        if self._invoice_repo.get_by_id(resolved_invoice_id) is None:
            raise RecordNotFoundError(
                f"Invoice '{resolved_invoice_id}' was not found.",
                details={"entity_type": "invoice", "entity_id": resolved_invoice_id},
            )

        now = self._clock()
        case_id = generate_uuid()
        run_id = generate_uuid()

        case = InvestigationCase(
            case_id=case_id,
            invoice_id=resolved_invoice_id,
            created_at=now,
            created_by_role=actor.role,
            created_by_label=actor.actor_label,
        )
        execution = InvestigationExecution(
            run_id=run_id,
            case_id=case_id,
            invoice_id=resolved_invoice_id,
            user_request=validated_req.user_request,
            status=InvestigationStatus.CREATED,
            current_step="CREATED",
            created_at=now,
            updated_at=now,
        )

        created = self._investigation_repo.create_case_and_investigation(
            case,
            execution,
            acquire_lock=True,
        )
        if request_id is not None:
            self._seen_request_ids[request_id] = created.run_id

        logger.info("Created investigation run_id=%s case_id=%s", created.run_id, created.case_id)
        return created

    def _ensure_pending_approval_persisted(
        self,
        execution: InvestigationExecution,
        pending_action: ApprovedActionPayload | None,
    ) -> ApprovalRequest:
        """Create the pending approval record idempotently when the graph pauses for approval."""
        existing_list = self._approval_repo.list_approvals(
            run_id=execution.run_id,
            page=1,
            page_size=20,
        ).items
        if existing_list:
            return existing_list[0]

        payload = pending_action or ApprovedActionPayload(
            case_id=execution.case_id,
            run_id=execution.run_id,
            invoice_id=execution.invoice_id,
            disposition=execution.disposition or InvestigationDisposition.REQUIRES_HUMAN_REVIEW,
            note_content=f"Proposed investigation case note for {execution.invoice_id or execution.case_id}.",
        )
        action_hash = compute_action_payload_hash(ActionType.CREATE_CASE_NOTE, payload)
        idempotency_key = f"create_case_note:{execution.run_id}:{execution.case_id}"
        approval = ApprovalRequest(
            approval_id=generate_uuid(),
            run_id=execution.run_id,
            case_id=execution.case_id,
            action_type=ActionType.CREATE_CASE_NOTE,
            action_payload=payload,
            action_hash=action_hash,
            idempotency_key=idempotency_key,
            approval_status=ApprovalStatus.PENDING,
            execution_status=ActionExecutionStatus.NOT_EXECUTED,
            created_at=self._clock(),
        )
        return self._approval_repo.create_approval(approval)

    def _sync_graph_result_to_execution(
        self,
        execution: InvestigationExecution,
        graph_result: dict[str, Any],
    ) -> InvestigationExecution:
        """Project LangGraph state onto the persisted investigations record and manage lock."""
        now = self._clock()
        is_interrupted = bool(graph_result.get("__interrupt__"))

        if is_interrupted:
            next_status = InvestigationStatus.WAITING_FOR_APPROVAL
            updated_partial = execution.model_copy(
                update={
                    "status": next_status,
                    "disposition": graph_result.get("decision"),
                    "current_step": "APPROVAL_GATE",
                    "plan": graph_result.get("investigation_plan"),
                    "tool_call_count": int(graph_result.get("tool_call_count", 0)),
                    "replan_count": int(graph_result.get("replan_count", 0)),
                    "last_error_code": graph_result.get("last_error_code"),
                    "last_error_message": graph_result.get("last_error_message"),
                    "updated_at": now,
                    "completed_at": None,
                }
            )
            saved = self._investigation_repo.update_execution(updated_partial)
            self._ensure_pending_approval_persisted(saved, graph_result.get("pending_approval_action"))
            self._investigation_repo.refresh_run_lock(execution.run_id, now=now)
            return saved

        next_status = graph_result.get("status", InvestigationStatus.COMPLETED)
        if not isinstance(next_status, InvestigationStatus):
            next_status = InvestigationStatus(str(next_status))

        # Never mark COMPLETED while approval is still PENDING.
        if graph_result.get("approval_requested") and graph_result.get("approval_status") == ApprovalStatus.PENDING:
            next_status = InvestigationStatus.WAITING_FOR_APPROVAL

        completed_at = now if next_status in TERMINAL_INVESTIGATION_STATUSES else None
        updated = execution.model_copy(
            update={
                "status": next_status,
                "disposition": graph_result.get("decision"),
                "current_step": graph_result.get("current_step"),
                "plan": graph_result.get("investigation_plan"),
                "final_report": graph_result.get("final_report"),
                "tool_call_count": int(graph_result.get("tool_call_count", 0)),
                "replan_count": int(graph_result.get("replan_count", 0)),
                "last_error_code": graph_result.get("last_error_code"),
                "last_error_message": graph_result.get("last_error_message"),
                "updated_at": now,
                "completed_at": completed_at,
            }
        )
        saved = self._investigation_repo.update_execution(updated)
        if next_status in TERMINAL_INVESTIGATION_STATUSES:
            self._investigation_repo.release_run_lock(execution.run_id)
        else:
            self._investigation_repo.refresh_run_lock(execution.run_id, now=now)
        return saved

    def _handle_execution_exception(
        self,
        execution: InvestigationExecution,
        exc: Exception,
    ) -> None:
        """Persist recoverable PAUSED state if a valid checkpoint exists, else FAILED."""
        now = self._clock()
        has_cp = False
        try:
            has_cp = self._checkpoint_manager.has_checkpoint(execution.run_id)
        except Exception:
            has_cp = False

        safe_msg = exc.message if isinstance(exc, TrustTraceError) else "Investigation execution failed."
        safe_code = exc.error_code if isinstance(exc, TrustTraceError) else ErrorCode.INTERNAL_ERROR

        if has_cp:
            cp = self._checkpoint_manager.get_checkpoint_tuple(execution.run_id)
            channel_vals = cp.checkpoint.get("channel_values", {}) if cp is not None else {}
            paused = execution.model_copy(
                update={
                    "status": InvestigationStatus.PAUSED,
                    "current_step": channel_vals.get("current_step", execution.current_step),
                    "plan": channel_vals.get("investigation_plan", execution.plan),
                    "tool_call_count": int(channel_vals.get("tool_call_count", execution.tool_call_count)),
                    "replan_count": int(channel_vals.get("replan_count", execution.replan_count)),
                    "last_error_code": safe_code,
                    "last_error_message": safe_msg,
                    "updated_at": now,
                    "completed_at": None,
                }
            )
            self._investigation_repo.update_execution(paused)
            return

        failed = execution.model_copy(
            update={
                "status": InvestigationStatus.FAILED,
                "disposition": InvestigationDisposition.INVESTIGATION_FAILED,
                "last_error_code": safe_code,
                "last_error_message": safe_msg,
                "updated_at": now,
                "completed_at": now,
            }
        )
        self._investigation_repo.update_execution(failed)
        self._investigation_repo.release_run_lock(execution.run_id)

    def execute_investigation(
        self,
        actor: ActorContext,
        run_id: str,
    ) -> InvestigationExecution:
        """Start synchronous LangGraph execution for a CREATED investigation."""
        check_role_permission(actor.role, "create_investigation")
        execution = self.get_investigation(run_id)
        validate_investigation_transition(execution.status, InvestigationStatus.RUNNING)

        lock = self._investigation_repo.get_active_run_lock()
        if lock is None:
            self._investigation_repo.acquire_run_lock(run_id, now=self._clock())
        elif lock.run_id != run_id:
            raise TrustTraceError(
                f"Cannot execute run '{run_id}': active lock held by '{lock.run_id}'.",
                error_code=ErrorCode.ACTIVE_RUN_EXISTS,
                details={"active_run_id": lock.run_id},
            )

        now = self._clock()
        running_exec = self._investigation_repo.update_execution(
            execution.model_copy(
                update={
                    "status": InvestigationStatus.RUNNING,
                    "started_at": execution.started_at or now,
                    "updated_at": now,
                }
            )
        )

        initial_state: InvestigationGraphState = create_initial_state(
            run_id=running_exec.run_id,
            case_id=running_exec.case_id,
            user_request=running_exec.user_request,
            invoice_id=running_exec.invoice_id,
            provider_name=self._provider.provider_name,
            is_mock_mode=self._provider.is_mock_mode,
            prompt_version=self._provider.prompt_version,
        )
        config = self._checkpoint_manager.config_for_run(run_id)
        graph = self._build_compiled_graph()

        try:
            result = graph.invoke(initial_state, config=config)
        except Exception as exc:
            self._handle_execution_exception(running_exec, exc)
            if isinstance(exc, TrustTraceError):
                raise
            raise TrustTraceError(
                "Investigation execution encountered an unexpected error.",
                error_code=ErrorCode.INTERNAL_ERROR,
            ) from exc

        return self._sync_graph_result_to_execution(running_exec, result)

    def resume_investigation(
        self,
        actor: ActorContext,
        run_id: str,
        *,
        resume_payload: dict[str, Any] | None = None,
    ) -> InvestigationExecution:
        """Resume an interrupted or approval-resolved investigation from its persisted checkpoint."""
        check_role_permission(actor.role, "resume_investigation")
        execution = self.get_investigation(run_id)

        if execution.status in TERMINAL_INVESTIGATION_STATUSES:
            raise InvalidStateTransitionError(
                f"Cannot resume investigation '{run_id}' in terminal status {execution.status.value}.",
                details={"run_id": run_id, "status": execution.status.value},
            )

        if execution.status == InvestigationStatus.CREATED:
            raise InvalidStateTransitionError(
                f"Investigation '{run_id}' has not started yet; call execute_investigation instead.",
                details={"run_id": run_id, "status": execution.status.value},
            )

        # Enforce approval boundary: never auto-resume or auto-execute while PENDING.
        approvals = self._approval_repo.list_approvals(run_id=run_id, page=1, page_size=20).items
        if execution.status == InvestigationStatus.WAITING_FOR_APPROVAL:
            if not approvals or approvals[0].approval_status == ApprovalStatus.PENDING:
                raise ApprovalRequiredError(
                    f"Investigation '{run_id}' is waiting for human approval and cannot resume yet.",
                    details={"run_id": run_id},
                )

        cp_tuple = self._checkpoint_manager.get_checkpoint_tuple(run_id)
        if cp_tuple is None:
            now = self._clock()
            self._investigation_repo.update_execution(
                execution.model_copy(
                    update={
                        "status": InvestigationStatus.FAILED,
                        "disposition": InvestigationDisposition.INVESTIGATION_FAILED,
                        "last_error_code": ErrorCode.CHECKPOINT_ERROR,
                        "last_error_message": "Valid LangGraph checkpoint missing; cannot resume.",
                        "updated_at": now,
                        "completed_at": now,
                    }
                )
            )
            self._investigation_repo.release_run_lock(run_id)
            raise StateRecoveryError(
                f"No valid checkpoint found for investigation run '{run_id}'.",
                details={"run_id": run_id},
            )

        lock = self._investigation_repo.get_active_run_lock()
        if lock is None:
            self._investigation_repo.acquire_run_lock(run_id, now=self._clock())
        elif lock.run_id != run_id:
            raise TrustTraceError(
                f"Cannot resume run '{run_id}': active lock held by '{lock.run_id}'.",
                error_code=ErrorCode.ACTIVE_RUN_EXISTS,
                details={"active_run_id": lock.run_id},
            )

        now = self._clock()
        running_exec = self._investigation_repo.update_execution(
            execution.model_copy(
                update={
                    "status": InvestigationStatus.RUNNING,
                    "last_error_code": None,
                    "last_error_message": None,
                    "updated_at": now,
                }
            )
        )

        config = self._checkpoint_manager.config_for_run(run_id)
        graph = self._build_compiled_graph()

        # Reconcile authoritative persisted approval state if interrupted at approval_gate.
        invoke_input: Any = None
        if resume_payload is not None:
            invoke_input = Command(resume=resume_payload)
        elif approvals and approvals[0].approval_status != ApprovalStatus.PENDING:
            app = approvals[0]
            note_id = None
            if app.execution_status == ActionExecutionStatus.SUCCEEDED:
                notes = self._approval_repo.list_case_notes_by_case(execution.case_id)
                matched = [n for n in notes if n.approval_id == app.approval_id]
                if matched:
                    note_id = matched[0].note_id
            invoke_input = Command(
                resume={
                    "approval_id": app.approval_id,
                    "approval_status": app.approval_status.value,
                    "execution_status": app.execution_status.value,
                    "decision_reason": app.decision_reason,
                    "note_id": note_id,
                }
            )

        try:
            result = graph.invoke(invoke_input, config=config)
        except Exception as exc:
            self._handle_execution_exception(running_exec, exc)
            if isinstance(exc, TrustTraceError):
                raise
            raise TrustTraceError(
                "Investigation resumption encountered an unexpected error.",
                error_code=ErrorCode.INTERNAL_ERROR,
            ) from exc

        return self._sync_graph_result_to_execution(running_exec, result)

    def get_investigation(self, run_id: str) -> InvestigationExecution:
        """Retrieve an investigation execution by run_id or raise RecordNotFoundError."""
        execution = self._investigation_repo.get_by_run_id(run_id)
        if execution is None:
            raise RecordNotFoundError(
                f"Investigation run '{run_id}' was not found.",
                details={"entity_type": "investigation", "entity_id": run_id},
            )
        return execution

    def get_investigation_status(self, run_id: str) -> InvestigationStatusSnapshot:
        """Retrieve persisted execution status, counters, and completed steps (no CoT)."""
        execution = self.get_investigation(run_id)
        completed_steps: list[str] = []
        cp_tuple = self._checkpoint_manager.get_checkpoint_tuple(run_id)
        if cp_tuple is not None:
            channel_vals = cp_tuple.checkpoint.get("channel_values", {})
            raw_steps = channel_vals.get("completed_steps", [])
            completed_steps = [str(s) for s in raw_steps]

        approvals = self._approval_repo.list_approvals(run_id=run_id, page=1, page_size=20).items
        app_status = approvals[0].approval_status if approvals else None

        return InvestigationStatusSnapshot(
            run_id=execution.run_id,
            case_id=execution.case_id,
            invoice_id=execution.invoice_id,
            status=execution.status,
            disposition=execution.disposition,
            current_step=execution.current_step,
            completed_steps=completed_steps,
            tool_call_count=execution.tool_call_count,
            replan_count=execution.replan_count,
            approval_status=app_status,
            last_error_code=execution.last_error_code,
            last_error_message=execution.last_error_message,
            updated_at=execution.updated_at,
        )

    def list_investigations(
        self,
        *,
        status: InvestigationStatus | None = None,
        invoice_id: str | None = None,
        case_id: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        page: int = DEFAULT_PAGE,
        page_size: int = DEFAULT_PAGE_SIZE,
        sort_by: str = "created_at",
        sort_order: str = "DESC",
    ) -> Page[InvestigationExecution]:
        """List paginated investigations with optional filters and allowlisted sorting."""
        return self._investigation_repo.list_investigations(
            status=status,
            invoice_id=invoice_id,
            case_id=case_id,
            date_from=date_from,
            date_to=date_to,
            page=page,
            page_size=page_size,
            sort_by=sort_by,
            sort_order=sort_order,
        )

    def list_evidence(
        self,
        run_id: str,
        *,
        source_type: EvidenceSourceType | None = None,
        page: int = DEFAULT_PAGE,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> Page[EvidenceRecord]:
        """Retrieve evidence records strictly scoped to run_id."""
        self.get_investigation(run_id)
        return self._evidence_repo.list_by_run(
            run_id,
            source_type=source_type,
            page=page,
            page_size=page_size,
        )

    def get_evidence(self, run_id: str, evidence_id: str) -> EvidenceRecord:
        """Retrieve one evidence record verifying it belongs to run_id."""
        self.get_investigation(run_id)
        record = self._evidence_repo.get_by_id(run_id, evidence_id)
        if record is None:
            raise RecordNotFoundError(
                f"Evidence '{evidence_id}' was not found for run '{run_id}'.",
                details={"run_id": run_id, "evidence_id": evidence_id},
            )
        return record

    def list_tool_events(
        self,
        run_id: str,
        *,
        status: ToolExecutionStatus | None = None,
        page: int = DEFAULT_PAGE,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> Page[ToolExecutionEvent]:
        """Retrieve chronological tool events scoped to run_id."""
        self.get_investigation(run_id)
        return self._audit_repo.list_tool_events(
            run_id,
            status=status,
            page=page,
            page_size=page_size,
        )

    def get_dashboard_summary(self) -> DashboardSummary:
        """Return aggregate investigation counts for the dashboard."""
        counts = self._investigation_repo.count_by_status()
        total = sum(counts.values())
        return DashboardSummary(
            total_investigations=total,
            completed_investigations=counts[InvestigationStatus.COMPLETED],
            needs_review_investigations=counts[InvestigationStatus.NEEDS_REVIEW],
            failed_investigations=counts[InvestigationStatus.FAILED],
            waiting_for_approval_investigations=counts[InvestigationStatus.WAITING_FOR_APPROVAL],
        )

    def get_recent_investigations(
        self,
        *,
        page: int = DEFAULT_PAGE,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> Page[InvestigationExecution]:
        """Retrieve recent investigations ordered newest first."""
        return self.list_investigations(
            page=page,
            page_size=page_size,
            sort_by="created_at",
            sort_order="DESC",
        )
