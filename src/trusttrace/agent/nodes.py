"""LangGraph workflow node implementations for TrustTrace investigations."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from langgraph.types import interrupt

from trusttrace.agent.providers.base import ModelProvider
from trusttrace.agent.state import InvestigationGraphState, validate_agent_state
from trusttrace.agent.tools.registry import ToolRegistry
from trusttrace.domain.enums import (
    ActionExecutionStatus,
    ActionType,
    ApprovalStatus,
    ErrorCode,
    EvidenceSourceType,
    InvestigationDisposition,
    InvestigationStatus,
    InvestigationStepStatus,
    ToolName,
)
from trusttrace.domain.exceptions import ModelProviderError
from trusttrace.domain.models.approval import ApprovalRequest, ApprovedActionPayload, CaseNote
from trusttrace.domain.models.evidence import (
    EvidenceRecord,
    EvidenceReference,
    JsonScalar,
    ToolExecutionEvent,
    ToolOutput,
)
from trusttrace.domain.models.investigation import InvestigationPlan, InvestigationStep
from trusttrace.domain.models.invoice import Invoice
from trusttrace.domain.models.purchase_order import PurchaseOrder
from trusttrace.domain.models.vendor import Vendor
from trusttrace.infrastructure.database.repositories.approval_repository import ApprovalRepository
from trusttrace.services.decision_engine import DecisionEngine, DecisionResult
from trusttrace.services.evidence_verifier import EvidenceVerificationResult, EvidenceVerifier
from trusttrace.services.policy_engine import PolicyEngine
from trusttrace.services.report_generator import ReportGenerator
from trusttrace.utils.datetime_utils import utc_now


def _resolve_step_inputs(
    raw_inputs: dict[str, JsonScalar],
    state: InvestigationGraphState,
) -> tuple[dict[str, JsonScalar], str | None]:
    """Resolve symbolic references (e.g., $invoice.po_id) from collected evidence ledger."""
    invoice_snap: dict[str, object] | None = None
    for record in state.get("evidence_ledger", []):
        if record.source_type == EvidenceSourceType.INVOICE:
            invoice_snap = record.content_snapshot
            break

    resolved: dict[str, JsonScalar] = {}
    for key, val in raw_inputs.items():
        if isinstance(val, str) and val.startswith("$"):
            if val == "$invoice.po_id":
                if invoice_snap is None or not invoice_snap.get("po_id"):
                    return resolved, "Invoice PO reference is unavailable because invoice was not retrieved."
                resolved[key] = str(invoice_snap["po_id"])
            elif val == "$invoice.vendor_id":
                if invoice_snap is None or not invoice_snap.get("vendor_id"):
                    return resolved, "Invoice vendor reference is unavailable because invoice was not retrieved."
                resolved[key] = str(invoice_snap["vendor_id"])
            elif val == "$run.case_id":
                resolved[key] = state["case_id"]
            elif val == "$run.run_id":
                resolved[key] = state["run_id"]
            else:
                return resolved, f"Unsupported symbolic reference '{val}'."
        else:
            resolved[key] = val
    return resolved, None


def _hydrate_entities_from_evidence(
    evidence_ledger: list[EvidenceRecord],
) -> tuple[Invoice | None, PurchaseOrder | None, Vendor | None]:
    """Reconstruct validated enterprise models strictly from collected evidence snapshots."""
    invoice: Invoice | None = None
    purchase_order: PurchaseOrder | None = None
    vendor: Vendor | None = None

    for record in evidence_ledger:
        if record.source_type == EvidenceSourceType.INVOICE and invoice is None:
            invoice = Invoice.model_validate(record.content_snapshot)
        elif record.source_type == EvidenceSourceType.PURCHASE_ORDER and purchase_order is None:
            purchase_order = PurchaseOrder.model_validate(record.content_snapshot)
        elif record.source_type == EvidenceSourceType.VENDOR and vendor is None:
            vendor = Vendor.model_validate(record.content_snapshot)

    return invoice, purchase_order, vendor


class InvestigationNodes:
    """Cohesive node callables wired into the TrustTrace LangGraph StateGraph."""

    def __init__(
        self,
        *,
        provider: ModelProvider,
        tool_registry: ToolRegistry,
        evidence_verifier: EvidenceVerifier,
        policy_engine: PolicyEngine,
        decision_engine: DecisionEngine,
        report_generator: ReportGenerator,
        max_tool_calls: int,
        max_replans: int,
        persist_audit: bool = False,
        persist_evidence: bool = False,
        interrupt_on_approval: bool = False,
        approval_repo: ApprovalRepository | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._provider = provider
        self._tool_registry = tool_registry
        self._evidence_verifier = evidence_verifier
        self._policy_engine = policy_engine
        self._decision_engine = decision_engine
        self._report_generator = report_generator
        self._max_tool_calls = max_tool_calls
        self._max_replans = max_replans
        self._persist_audit = persist_audit
        self._persist_evidence = persist_evidence
        self._interrupt_on_approval = interrupt_on_approval
        self._approval_repo = approval_repo
        self._clock = clock or utc_now

    def parse_request(self, state: InvestigationGraphState) -> dict[str, object]:
        """Parse natural-language user input into a validated ParsedRequest."""
        try:
            parsed = self._provider.parse_request(
                state["user_request"],
                invoice_id_hint=state.get("invoice_id"),
            )
        except ModelProviderError as exc:
            return {
                "current_step": "REQUEST_PARSER",
                "status": InvestigationStatus.FAILED,
                "decision": InvestigationDisposition.INVESTIGATION_FAILED,
                "last_error_code": exc.error_code,
                "last_error_message": exc.message,
                "fatal_error": True,
                "unresolved_questions": [
                    *state.get("unresolved_questions", []),
                    exc.message,
                ],
            }

        resolved_invoice_id = parsed.invoice_id or state.get("invoice_id")
        return {
            "parsed_request": parsed,
            "invoice_id": resolved_invoice_id,
            "current_step": "PLANNING",
            "status": InvestigationStatus.PLANNING,
            "provider_name": self._provider.provider_name,
            "is_mock_mode": self._provider.is_mock_mode,
            "prompt_version": self._provider.prompt_version,
        }

    def planner(self, state: InvestigationGraphState) -> dict[str, object]:
        """Generate and validate a bounded InvestigationPlan or bounded replan."""
        parsed = state.get("parsed_request")
        if parsed is None:
            return {
                "status": InvestigationStatus.FAILED,
                "decision": InvestigationDisposition.INVESTIGATION_FAILED,
                "last_error_code": ErrorCode.VALIDATION_ERROR,
                "last_error_message": "Cannot plan investigation without a validated ParsedRequest.",
                "fatal_error": True,
            }

        is_replan = bool(state.get("needs_replan", False))
        replan_count = state.get("replan_count", 0)
        if is_replan and replan_count >= self._max_replans:
            return {
                "needs_replan": False,
                "current_step": "POLICY_EVALUATOR",
                "unresolved_questions": [
                    *state.get("unresolved_questions", []),
                    f"Replanning limit ({self._max_replans}) exhausted.",
                ],
            }

        remaining_budget = max(0, self._max_tool_calls - state.get("tool_call_count", 0))
        if remaining_budget == 0:
            return {
                "needs_replan": False,
                "current_step": "EVIDENCE_VERIFIER",
                "unresolved_questions": [
                    *state.get("unresolved_questions", []),
                    f"Tool-call budget ({self._max_tool_calls}) exhausted before planning.",
                ],
            }

        existing_types = [r.source_type for r in state.get("evidence_ledger", [])]
        verification = state.get("verification_result")
        missing_reqs = verification.missing_requirements if verification is not None else []

        try:
            plan = self._provider.generate_plan(
                parsed,
                available_tools=self._tool_registry.list_tool_names(read_only_only=True),
                max_tool_calls=remaining_budget,
                existing_evidence_types=existing_types,
                missing_requirements=missing_reqs,
                is_replan=is_replan,
                prior_observations=state.get("tool_observations", []),
            )
        except ModelProviderError as exc:
            return {
                "current_step": "PLANNING",
                "status": InvestigationStatus.FAILED,
                "decision": InvestigationDisposition.INVESTIGATION_FAILED,
                "last_error_code": exc.error_code,
                "last_error_message": exc.message,
                "fatal_error": True,
                "unresolved_questions": [
                    *state.get("unresolved_questions", []),
                    exc.message,
                ],
            }

        # Validate plan steps against ToolRegistry allowlist and remaining tool-call budget.
        completed_steps = set(state.get("completed_steps", []))
        prior_success_signatures = {
            (ev.tool_name.value, tuple(sorted(ev.input_summary.items())))
            for ev in state.get("tool_trace", [])
            if ev.status.value == "SUCCEEDED"
        }

        validated_steps: list[InvestigationStep] = []
        questions = list(state.get("unresolved_questions", []))
        approval_requested = state.get("approval_requested", False)
        approval_status = state.get("approval_status")
        pending_action = state.get("pending_approval_action")

        for step in plan.steps:
            try:
                registered = self._tool_registry.get_tool(step.required_tool)
            except Exception:
                return {
                    "status": InvestigationStatus.FAILED,
                    "decision": InvestigationDisposition.INVESTIGATION_FAILED,
                    "last_error_code": ErrorCode.TOOL_NOT_ALLOWED,
                    "last_error_message": f"Plan referenced unapproved tool '{step.required_tool}'.",
                    "fatal_error": True,
                }

            if step.step_id in completed_steps:
                continue

            # Never autonomously execute create_case_note; capture as approval-gated pending action.
            if registered.requires_approval:
                approval_requested = True
                approval_status = ApprovalStatus.PENDING
                note_content = str(
                    step.required_inputs.get("note_content")
                    or f"Proposed investigation note for {state.get('invoice_id') or state['case_id']}."
                )
                pending_action = ApprovedActionPayload(
                    case_id=state["case_id"],
                    run_id=state["run_id"],
                    invoice_id=state.get("invoice_id"),
                    disposition=InvestigationDisposition.REQUIRES_HUMAN_REVIEW,
                    note_content=note_content,
                )
                questions.append(
                    "Case-note creation requested by plan; blocked pending explicit human approval."
                )
                # Still include step in plan if needed, or mark approval gate directly;
                # keeping step allows ToolRegistry to also audit-reject if executed.
            if is_replan:
                sig = (
                    step.required_tool.value,
                    tuple(sorted((k, v) for k, v in step.required_inputs.items())),
                )
                if sig in prior_success_signatures:
                    continue

            if len(validated_steps) >= remaining_budget:
                questions.append(
                    f"Plan truncated to remaining tool-call budget ({remaining_budget})."
                )
                break
            validated_steps.append(step)

        if not validated_steps:
            return {
                "investigation_plan": plan,
                "needs_replan": False,
                "replan_count": replan_count + (1 if is_replan else 0),
                "approval_requested": approval_requested,
                "approval_status": approval_status,
                "pending_approval_action": pending_action,
                "unresolved_questions": list(dict.fromkeys(questions)),
                "current_step": "APPROVAL_GATE" if approval_requested else "EVIDENCE_VERIFIER",
                "status": InvestigationStatus.RUNNING,
            }

        validated_plan = InvestigationPlan(
            plan_id=plan.plan_id,
            steps=validated_steps,
            created_at=plan.created_at,
            rationale=plan.rationale,
        )
        return {
            "investigation_plan": validated_plan,
            "needs_replan": False,
            "replan_count": replan_count + (1 if is_replan else 0),
            "approval_requested": approval_requested,
            "approval_status": approval_status,
            "pending_approval_action": pending_action,
            "unresolved_questions": list(dict.fromkeys(questions)),
            "current_step": validated_steps[0].step_id,
            "status": InvestigationStatus.RUNNING,
        }

    def execute_tools(self, state: InvestigationGraphState) -> dict[str, object]:
        """Execute the next pending step in the validated plan through ToolRegistry."""
        plan = state.get("investigation_plan")
        completed = list(state.get("completed_steps", []))
        if plan is None:
            return {"current_step": "EVIDENCE_VERIFIER"}

        next_step: InvestigationStep | None = None
        for step in plan.steps:
            if step.step_id not in completed:
                next_step = step
                break

        if next_step is None:
            return {"current_step": "EVIDENCE_VERIFIER"}

        current_calls = state.get("tool_call_count", 0)
        if current_calls >= self._max_tool_calls:
            return {
                "current_step": "EVIDENCE_VERIFIER",
                "unresolved_questions": [
                    *state.get("unresolved_questions", []),
                    f"Reached maximum tool-call limit ({self._max_tool_calls}); stopped further tool calls.",
                ],
            }

        resolved_inputs, resolve_error = _resolve_step_inputs(next_step.required_inputs, state)
        if resolve_error is not None:
            completed.append(next_step.step_id)
            next_step.status = InvestigationStepStatus.SKIPPED
            return {
                "completed_steps": completed,
                "current_step": next_step.step_id,
                "unresolved_questions": [
                    *state.get("unresolved_questions", []),
                    f"Skipped step '{next_step.step_id}': {resolve_error}",
                ],
            }

        trace = list(state.get("tool_trace", []))
        next_seq = len(trace) + 1
        invocation = self._tool_registry.execute_tool(
            next_step.required_tool,
            resolved_inputs,
            run_id=state["run_id"],
            case_id=state["case_id"],
            related_step=next_step.step_id,
            current_tool_call_count=current_calls,
            next_sequence_no=next_seq,
            persist_audit=self._persist_audit,
            persist_evidence=self._persist_evidence,
        )

        updated_trace = [*trace, *invocation.tool_events]
        updated_observations = [*state.get("tool_observations", []), invocation.tool_output]

        # Append newly retrieved evidence while preserving existing ledger entries without duplicates.
        updated_ledger: list[EvidenceRecord] = list(state.get("evidence_ledger", []))
        seen_keys = {(rec.source_type, rec.source_id) for rec in updated_ledger}
        for rec in invocation.evidence_records:
            key = (rec.source_type, rec.source_id)
            if key not in seen_keys:
                seen_keys.add(key)
                updated_ledger.append(rec)

        updated_refs = [
            EvidenceReference(
                evidence_id=rec.evidence_id,
                source_type=rec.source_type,
                source_id=rec.source_id,
                related_step=rec.related_step,
            )
            for rec in updated_ledger
        ]

        completed.append(next_step.step_id)
        next_step.status = (
            InvestigationStepStatus.COMPLETED
            if invocation.tool_output.success
            else InvestigationStepStatus.FAILED
        )

        questions = list(state.get("unresolved_questions", []))
        if not invocation.tool_output.success and invocation.tool_output.error_message:
            questions.append(invocation.tool_output.error_message)

        approval_requested = state.get("approval_requested", False) or invocation.approval_required
        approval_status = state.get("approval_status")
        pending_action = state.get("pending_approval_action")
        if invocation.approval_required:
            approval_status = ApprovalStatus.PENDING
            pending_action = pending_action or ApprovedActionPayload(
                case_id=state["case_id"],
                run_id=state["run_id"],
                invoice_id=state.get("invoice_id"),
                disposition=InvestigationDisposition.REQUIRES_HUMAN_REVIEW,
                note_content=str(
                    resolved_inputs.get("note_content")
                    or f"Proposed note for {state.get('invoice_id') or state['case_id']}."
                ),
            )

        updates: dict[str, object] = {
            "current_step": next_step.step_id,
            "completed_steps": completed,
            "tool_observations": updated_observations,
            "evidence_ledger": updated_ledger,
            "evidence_references": updated_refs,
            "tool_trace": updated_trace,
            "tool_call_count": current_calls + invocation.calls_consumed,
            "retry_count": state.get("retry_count", 0) + invocation.retries_used,
            "unresolved_questions": list(dict.fromkeys(questions)),
            "approval_requested": approval_requested,
            "approval_status": approval_status,
            "pending_approval_action": pending_action,
            "lookup_failed": state.get("lookup_failed", False) or invocation.lookup_failed,
        }
        if invocation.tool_output.error_code is not None:
            updates["last_error_code"] = invocation.tool_output.error_code
            updates["last_error_message"] = invocation.tool_output.error_message

        return updates

    def evidence_verifier(self, state: InvestigationGraphState) -> dict[str, object]:
        """Verify evidence ledger completeness, provenance, and consistency deterministically."""
        ledger = list(state.get("evidence_ledger", []))
        verification = self._evidence_verifier.verify(
            run_id=state["run_id"],
            evidence_records=ledger,
            expected_invoice_id=state.get("invoice_id"),
            perform_source_checks=True,
        )

        # Invoke provider evidence summarization (strictly non-authoritative).
        questions = list(state.get("unresolved_questions", []))
        try:
            ev_summary = self._provider.summarize_evidence(ledger, verification)
            for flag in ev_summary.untrusted_content_flags:
                questions.append(flag)
        except ModelProviderError as exc:
            return {
                "verification_result": verification,
                "current_step": "EVIDENCE_VERIFIER",
                "status": InvestigationStatus.FAILED,
                "decision": InvestigationDisposition.INVESTIGATION_FAILED,
                "last_error_code": exc.error_code,
                "last_error_message": exc.message,
                "fatal_error": True,
                "unresolved_questions": list(dict.fromkeys([*questions, exc.message])),
            }

        should_replan = (
            not verification.all_mandatory_present
            and not verification.has_conflicts
            and not state.get("lookup_failed", False)
            and state.get("replan_count", 0) < self._max_replans
            and state.get("tool_call_count", 0) < self._max_tool_calls
        )

        return {
            "verification_result": verification,
            "needs_replan": should_replan,
            "current_step": "EVIDENCE_VERIFIER",
            "unresolved_questions": list(dict.fromkeys(questions)),
        }

    def policy_evaluator(self, state: InvestigationGraphState) -> dict[str, object]:
        """Evaluate retrieved evidence against deterministic procurement policy rules."""
        ledger = list(state.get("evidence_ledger", []))
        invoice, purchase_order, vendor = _hydrate_entities_from_evidence(ledger)

        if invoice is None:
            from trusttrace.domain.models.policy import PolicyEvaluationResult

            policy_result = PolicyEvaluationResult(
                missing_policy_data=True,
                reason="Invoice record was not retrieved; policy rules cannot be evaluated.",
            )
            return {
                "policy_result": policy_result,
                "variance": None,
                "current_step": "POLICY_EVALUATOR",
            }

        variance = self._policy_engine.calculate_variance(invoice, purchase_order)
        policy_result = self._policy_engine.evaluate(
            invoice,
            purchase_order,
            variance=variance,
        )
        return {
            "policy_result": policy_result,
            "variance": variance,
            "current_step": "POLICY_EVALUATOR",
        }

    def decision_generator(self, state: InvestigationGraphState) -> dict[str, object]:
        """Determine authoritative primary disposition via DecisionEngine."""
        ledger = list(state.get("evidence_ledger", []))
        invoice, purchase_order, vendor = _hydrate_entities_from_evidence(ledger)
        verification = state.get("verification_result")
        policy_result = state.get("policy_result")

        assert verification is not None
        assert policy_result is not None

        decision_result = self._decision_engine.decide(
            invoice=invoice,
            purchase_order=purchase_order,
            vendor=vendor,
            policy_result=policy_result,
            verification_result=verification,
            variance=state.get("variance"),
            evidence_records=ledger,
            lookup_failed=state.get("lookup_failed", False),
            lookup_error_message=state.get("last_error_message"),
            unresolved_questions=state.get("unresolved_questions", []),
        )

        if state.get("approval_requested"):
            next_status = InvestigationStatus.WAITING_FOR_APPROVAL
        elif decision_result.disposition == InvestigationDisposition.INVESTIGATION_FAILED:
            next_status = InvestigationStatus.FAILED
        elif decision_result.disposition in {
            InvestigationDisposition.MISSING_EVIDENCE,
            InvestigationDisposition.CONFLICTING_EVIDENCE,
            InvestigationDisposition.REQUIRES_HUMAN_REVIEW,
        }:
            next_status = InvestigationStatus.NEEDS_REVIEW
        else:
            next_status = InvestigationStatus.COMPLETED

        updated_pending = state.get("pending_approval_action")
        if updated_pending is not None:
            updated_pending = updated_pending.model_copy(
                update={"disposition": decision_result.disposition}
            )

        return {
            "decision_result": decision_result,
            "decision": decision_result.disposition,
            "confidence": decision_result.confidence,
            "unresolved_questions": decision_result.unresolved_questions,
            "pending_approval_action": updated_pending,
            "status": next_status,
            "current_step": "DECISION_GENERATOR",
        }

    def approval_gate(self, state: InvestigationGraphState) -> dict[str, object]:
        """Pause consequential write operations pending explicit human approval."""
        questions = list(state.get("unresolved_questions", []))

        if not self._interrupt_on_approval:
            questions.append(
                "Case-note write operation is gated in PENDING approval status; "
                "explicit reviewer approval is required before execution."
            )
            return {
                "status": InvestigationStatus.WAITING_FOR_APPROVAL,
                "approval_status": ApprovalStatus.PENDING,
                "execution_status": ActionExecutionStatus.NOT_EXECUTED,
                "approval_requested": True,
                "current_step": "APPROVAL_GATE",
                "unresolved_questions": list(dict.fromkeys(questions)),
            }

        pending_action = state.get("pending_approval_action")
        interrupt_payload = {
            "run_id": state["run_id"],
            "case_id": state["case_id"],
            "action_type": ActionType.CREATE_CASE_NOTE.value,
            "pending_action": (
                pending_action.model_dump(mode="json") if pending_action is not None else None
            ),
        }
        resolution = interrupt(interrupt_payload)

        # Always prefer authoritative persisted approval state over resume payload/checkpoint.
        persisted_approval: ApprovalRequest | None = None
        if self._approval_repo is not None:
            if isinstance(resolution, dict) and resolution.get("approval_id"):
                persisted_approval = self._approval_repo.get_by_id(str(resolution["approval_id"]))
            if persisted_approval is None:
                found = self._approval_repo.list_approvals(
                    run_id=state["run_id"], page=1, page_size=20
                ).items
                if found:
                    persisted_approval = found[0]

        if persisted_approval is not None:
            app_status = persisted_approval.approval_status
            exec_status = persisted_approval.execution_status
            app_id: str | None = persisted_approval.approval_id
            reason = persisted_approval.decision_reason
            note_id: str | None = None
            if exec_status == ActionExecutionStatus.SUCCEEDED and self._approval_repo is not None:
                notes = self._approval_repo.list_case_notes_by_case(state["case_id"])
                matching = [n for n in notes if n.approval_id == persisted_approval.approval_id]
                if matching:
                    note_id = matching[0].note_id
        elif isinstance(resolution, dict):
            app_status = ApprovalStatus(str(resolution.get("approval_status", "PENDING")))
            exec_status = ActionExecutionStatus(
                str(resolution.get("execution_status", "NOT_EXECUTED"))
            )
            app_id = str(resolution["approval_id"]) if resolution.get("approval_id") else None
            reason = (
                str(resolution["decision_reason"])
                if resolution.get("decision_reason") is not None
                else None
            )
            note_id = str(resolution["note_id"]) if resolution.get("note_id") else None
        else:
            app_status = ApprovalStatus.PENDING
            exec_status = ActionExecutionStatus.NOT_EXECUTED
            app_id = None
            reason = None
            note_id = None

        decision_disp = state.get("decision")
        if app_status == ApprovalStatus.PENDING:
            next_status = InvestigationStatus.WAITING_FOR_APPROVAL
        elif exec_status == ActionExecutionStatus.FAILED:
            next_status = InvestigationStatus.FAILED
            questions.append(
                f"Approval {app_id or ''} was granted, but case-note execution failed."
            )
        elif decision_disp in {
            InvestigationDisposition.MISSING_EVIDENCE,
            InvestigationDisposition.CONFLICTING_EVIDENCE,
            InvestigationDisposition.REQUIRES_HUMAN_REVIEW,
        }:
            next_status = InvestigationStatus.NEEDS_REVIEW
        else:
            next_status = InvestigationStatus.COMPLETED

        if app_status == ApprovalStatus.REJECTED:
            questions.append(
                f"Proposed case-note approval {app_id or ''} was REJECTED; no write occurred."
            )

        return {
            "status": next_status,
            "approval_status": app_status,
            "execution_status": exec_status,
            "approval_id": app_id,
            "executed_note_id": note_id,
            "approval_decision_reason": reason,
            "approval_requested": True,
            "current_step": "APPROVAL_GATE",
            "unresolved_questions": list(dict.fromkeys(questions)),
        }

    def report_generator(self, state: InvestigationGraphState) -> dict[str, object]:
        """Generate citation-validated final InvestigationReport without altering disposition."""
        if state.get("fatal_error"):
            invoice_id = state.get("invoice_id")
            if not invoice_id:
                validate_agent_state(state)
                return {
                    "status": InvestigationStatus.FAILED,
                    "decision": InvestigationDisposition.INVESTIGATION_FAILED,
                    "final_report": None,
                    "current_step": "REPORT_GENERATOR",
                }

            ledger = list(state.get("evidence_ledger", []))
            verification = state.get("verification_result") or EvidenceVerificationResult(
                run_id=state["run_id"],
                all_mandatory_present=False,
                all_verified=False,
                has_conflicts=False,
                has_unverified=bool(ledger),
                summary=state.get("last_error_message") or "Investigation terminated due to error.",
            )
            failed_decision = DecisionResult(
                disposition=InvestigationDisposition.INVESTIGATION_FAILED,
                is_definitive=False,
                requires_human_review=True,
                confidence="0 evidence items verified",
                summary=state.get("last_error_message") or "Investigation failed.",
                unresolved_questions=list(state.get("unresolved_questions", [])),
                limitations=["Investigation aborted before deterministic evaluation completed."],
            )
            report = self._report_generator.generate(
                run_id=state["run_id"],
                case_id=state["case_id"],
                invoice_id=invoice_id,
                decision=failed_decision,
                verification=verification,
                evidence_records=ledger,
                generated_at=self._clock(),
                provider=self._provider.provider_name,
                is_mock_mode=self._provider.is_mock_mode,
            )
            next_state = dict(state)
            next_state.update(
                {
                    "status": InvestigationStatus.FAILED,
                    "decision": InvestigationDisposition.INVESTIGATION_FAILED,
                    "final_report": report,
                    "current_step": "REPORT_GENERATOR",
                }
            )
            validate_agent_state(next_state)  # type: ignore[arg-type]
            return {
                "status": InvestigationStatus.FAILED,
                "decision": InvestigationDisposition.INVESTIGATION_FAILED,
                "final_report": report,
                "current_step": "REPORT_GENERATOR",
            }

        decision_result = state.get("decision_result")
        verification = state.get("verification_result")
        ledger = list(state.get("evidence_ledger", []))
        assert decision_result is not None
        assert verification is not None

        invoice_id = state.get("invoice_id")
        if not invoice_id:
            return {
                "status": InvestigationStatus.FAILED,
                "decision": InvestigationDisposition.INVESTIGATION_FAILED,
                "last_error_code": ErrorCode.VALIDATION_ERROR,
                "last_error_message": "Cannot generate invoice report without a valid invoice_id.",
                "final_report": None,
                "current_step": "REPORT_GENERATOR",
            }

        persisted_approval: ApprovalRequest | None = None
        persisted_note: CaseNote | None = None
        if self._approval_repo is not None:
            approval_id = state.get("approval_id")
            if approval_id:
                persisted_approval = self._approval_repo.get_by_id(approval_id)
            if persisted_approval is None and state.get("approval_requested"):
                found = self._approval_repo.list_approvals(
                    run_id=state["run_id"], page=1, page_size=20
                ).items
                if found:
                    persisted_approval = found[0]
            if persisted_approval is not None:
                notes = self._approval_repo.list_case_notes_by_case(state["case_id"])
                matching = [n for n in notes if n.approval_id == persisted_approval.approval_id]
                if matching:
                    persisted_note = matching[0]

        # Let provider phrase narrative without allowing it to change disposition or findings.
        try:
            narrative = self._provider.generate_report_narrative(decision_result, verification)
            extra_limitations = list(decision_result.limitations)
            if persisted_approval is None and state.get("approval_requested"):
                app_stat = state.get("approval_status")
                exec_stat = state.get("execution_status")
                if app_stat == ApprovalStatus.REJECTED:
                    extra_limitations.append(
                        "Proposed case-note write operation was REJECTED; no case note was created."
                    )
                elif app_stat == ApprovalStatus.APPROVED and exec_stat == ActionExecutionStatus.SUCCEEDED:
                    extra_limitations.append(
                        f"Approved case note {state.get('executed_note_id') or ''} executed."
                    )
                elif app_stat == ApprovalStatus.APPROVED and exec_stat == ActionExecutionStatus.FAILED:
                    extra_limitations.append(
                        "Proposed case-note write operation was APPROVED, but execution FAILED."
                    )
                else:
                    extra_limitations.append(
                        "Proposed case-note write operation is PENDING human approval; no case note was created."
                    )
            grounded_decision = decision_result.model_copy(
                update={
                    "summary": narrative.executive_summary,
                    "recommendations": narrative.recommendations or decision_result.recommendations,
                    "limitations": list(dict.fromkeys(extra_limitations)),
                }
            )
        except ModelProviderError as exc:
            return {
                "status": InvestigationStatus.FAILED,
                "decision": InvestigationDisposition.INVESTIGATION_FAILED,
                "last_error_code": exc.error_code,
                "last_error_message": exc.message,
                "fatal_error": True,
                "final_report": None,
                "current_step": "REPORT_GENERATOR",
                "unresolved_questions": [
                    *state.get("unresolved_questions", []),
                    exc.message,
                ],
            }

        report = self._report_generator.generate(
            run_id=state["run_id"],
            case_id=state["case_id"],
            invoice_id=invoice_id,
            decision=grounded_decision,
            verification=verification,
            evidence_records=ledger,
            generated_at=self._clock(),
            provider=self._provider.provider_name,
            is_mock_mode=self._provider.is_mock_mode,
            approval=persisted_approval,
            case_note=persisted_note,
        )

        final_state = dict(state)
        final_state["final_report"] = report
        final_state["current_step"] = "REPORT_GENERATOR"
        validate_agent_state(final_state)  # type: ignore[arg-type]

        return {
            "final_report": report,
            "current_step": "REPORT_GENERATOR",
        }
