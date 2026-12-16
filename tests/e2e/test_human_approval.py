"""End-to-end tests for TrustTrace persistent checkpointing, pause/resume, and human approval."""

from __future__ import annotations

from pathlib import Path

import pytest

from trusttrace.agent.providers.mock import MockProvider
from trusttrace.application import TrustTraceAppContext
from trusttrace.domain.enums import (
    ActionExecutionStatus,
    ApplicationRole,
    ApprovalStatus,
    InvestigationDisposition,
    InvestigationStatus,
    ReportExportFormat,
    ToolExecutionStatus,
    ToolName,
)
from trusttrace.domain.exceptions import AuthorizationError, DuplicateActionError
from trusttrace.domain.models.investigation import ActorContext
from trusttrace.infrastructure.database.initialize import initialize_database
from trusttrace.infrastructure.database.seed import seed_synthetic_data


def _actor(role: ApplicationRole) -> ActorContext:
    return ActorContext(
        actor_id=f"e2e-{role.value.lower()}",
        role=role,
        actor_label=f"E2E {role.value.title()}",
    )


def _setup_seeded_db(db_path: Path) -> Path:
    initialize_database(db_path)
    seed_synthetic_data(db_path=db_path)
    return db_path


def test_e2e_normal_investigation_completes_without_approval(tmp_path: Path) -> None:
    db_path = _setup_seeded_db(tmp_path / "e2e_normal.db")
    investigator = _actor(ApplicationRole.INVESTIGATOR)
    reviewer = _actor(ApplicationRole.REVIEWER)

    with TrustTraceAppContext(db_path=db_path, provider=MockProvider()) as ctx:
        created = ctx.investigation_service.create_investigation(
            investigator,
            invoice_id="INV-1001",
            user_request="Investigate invoice INV-1001",
        )
        completed = ctx.investigation_service.execute_investigation(investigator, created.run_id)
        assert completed.status == InvestigationStatus.COMPLETED
        assert completed.disposition == InvestigationDisposition.MATCHED
        assert ctx.approval_service.get_pending_approvals(reviewer).total_items == 0
        assert ctx.investigation_repo.get_active_run_lock() is None

        report = ctx.report_service.get_investigation_report(completed.run_id)
        assert report.disposition == InvestigationDisposition.MATCHED
        assert not any("case note" in lim.lower() for lim in report.limitations)


def test_e2e_approval_pause_restart_approve_resume_and_duplicate_guard(
    tmp_path: Path,
) -> None:
    db_path = _setup_seeded_db(tmp_path / "e2e_approve_restart.db")
    investigator = _actor(ApplicationRole.INVESTIGATOR)
    reviewer = _actor(ApplicationRole.REVIEWER)

    # Session 1: Investigator starts discrepancy investigation; graph interrupts at approval gate.
    with TrustTraceAppContext(
        db_path=db_path,
        provider=MockProvider(propose_case_note=True),
    ) as ctx_before_restart:
        created = ctx_before_restart.investigation_service.create_investigation(
            investigator,
            invoice_id="INV-1047",
            user_request="Investigate INV-1047",
        )
        run_id = created.run_id
        case_id = created.case_id

        paused = ctx_before_restart.investigation_service.execute_investigation(
            investigator,
            run_id,
        )
        assert paused.status == InvestigationStatus.WAITING_FOR_APPROVAL
        assert paused.disposition == InvestigationDisposition.DISCREPANCY_FOUND
        assert ctx_before_restart.approval_service.get_case_notes(case_id) == []
        assert ctx_before_restart.investigation_repo.get_active_run_lock() is not None
        pre_restart_tool_count = paused.tool_call_count
        assert pre_restart_tool_count > 0

    # Session 2: Simulated process restart with brand-new app context on same SQLite DB.
    with TrustTraceAppContext(
        db_path=db_path,
        provider=MockProvider(propose_case_note=True),
    ) as ctx_after_restart:
        # Pending approval survives restart.
        pending_page = ctx_after_restart.approval_service.get_pending_approvals(
            reviewer,
            run_id=run_id,
        )
        assert pending_page.total_items == 1
        pending_approval = pending_page.items[0]
        assert pending_approval.approval_status == ApprovalStatus.PENDING
        assert pending_approval.execution_status == ActionExecutionStatus.NOT_EXECUTED
        assert pending_approval.action_payload.invoice_id == "INV-1047"
        assert pending_approval.action_payload.disposition == InvestigationDisposition.DISCREPANCY_FOUND

        # Investigator remains blocked from approving.
        with pytest.raises(AuthorizationError):
            ctx_after_restart.approval_service.approve_case_note(
                investigator,
                pending_approval.approval_id,
            )

        # Reviewer approves the exact pending action; note executes once and graph resumes.
        outcome = ctx_after_restart.approval_service.approve_case_note(
            reviewer,
            pending_approval.approval_id,
            decision_reason="Confirmed $500 discrepancy with receiving variance.",
            expected_run_id=run_id,
            expected_case_id=case_id,
        )
        assert outcome.approval.approval_status == ApprovalStatus.APPROVED
        assert outcome.approval.execution_status == ActionExecutionStatus.SUCCEEDED
        assert outcome.case_note is not None
        assert outcome.investigation is not None
        assert outcome.investigation.status == InvestigationStatus.COMPLETED
        assert outcome.investigation.disposition == InvestigationDisposition.DISCREPANCY_FOUND
        # Resuming did not re-execute earlier read-only tools.
        assert outcome.investigation.tool_call_count == pre_restart_tool_count
        assert ctx_after_restart.investigation_repo.get_active_run_lock() is None

        notes = ctx_after_restart.approval_service.get_case_notes(case_id)
        assert len(notes) == 1
        assert notes[0].note_id == outcome.case_note.note_id

        # Duplicate execution request cannot duplicate the case note.
        with pytest.raises(DuplicateActionError):
            ctx_after_restart.approval_service.execute_approved_case_note(
                reviewer,
                pending_approval.approval_id,
            )
        assert len(ctx_after_restart.approval_service.get_case_notes(case_id)) == 1

        # Final report accurately reflects approval and execution status.
        report = ctx_after_restart.report_service.get_investigation_report(run_id)
        assert report.disposition == InvestigationDisposition.DISCREPANCY_FOUND
        assert any(
            f"Approved case note {outcome.case_note.note_id}" in lim
            and pending_approval.approval_id in lim
            for lim in report.limitations
        )
        md = ctx_after_restart.report_service.export_investigation_report(
            run_id,
            ReportExportFormat.MARKDOWN,
        )
        assert outcome.case_note.note_id in md
        assert pending_approval.approval_id in md


def test_e2e_rejected_action_across_restart_never_creates_case_note(tmp_path: Path) -> None:
    db_path = _setup_seeded_db(tmp_path / "e2e_reject_restart.db")
    investigator = _actor(ApplicationRole.INVESTIGATOR)
    reviewer = _actor(ApplicationRole.REVIEWER)

    with TrustTraceAppContext(
        db_path=db_path,
        provider=MockProvider(propose_case_note=True),
    ) as ctx1:
        created = ctx1.investigation_service.create_investigation(
            investigator,
            invoice_id="INV-1047",
            user_request="Investigate INV-1047",
        )
        run_id = created.run_id
        case_id = created.case_id
        paused = ctx1.investigation_service.execute_investigation(investigator, run_id)
        assert paused.status == InvestigationStatus.WAITING_FOR_APPROVAL

    with TrustTraceAppContext(
        db_path=db_path,
        provider=MockProvider(propose_case_note=True),
    ) as ctx2:
        pending = ctx2.approval_service.get_pending_approvals(reviewer, run_id=run_id)
        approval_id = pending.items[0].approval_id

        outcome = ctx2.approval_service.reject_case_note(
            reviewer,
            approval_id,
            decision_reason="Do not post note; AP team reviewing credit adjustment.",
        )
        assert outcome.approval.approval_status == ApprovalStatus.REJECTED
        assert outcome.approval.execution_status == ActionExecutionStatus.NOT_EXECUTED
        assert outcome.case_note is None
        assert outcome.investigation is not None
        assert outcome.investigation.status == InvestigationStatus.COMPLETED
        assert ctx2.approval_service.get_case_notes(case_id) == []
        assert ctx2.investigation_repo.get_active_run_lock() is None

        report = ctx2.report_service.get_investigation_report(run_id)
        assert any("REJECTED" in lim and approval_id in lim for lim in report.limitations)

        audit_events = ctx2.investigation_service.list_tool_events(run_id, page_size=50).items
        assert any(
            ev.tool_name == ToolName.CREATE_CASE_NOTE
            and ev.status == ToolExecutionStatus.REJECTED
            for ev in audit_events
        )


def test_e2e_paused_run_recovery_preserves_state_across_restart(tmp_path: Path) -> None:
    db_path = _setup_seeded_db(tmp_path / "e2e_paused_recovery.db")
    investigator = _actor(ApplicationRole.INVESTIGATOR)
    reviewer = _actor(ApplicationRole.REVIEWER)

    # First run completes normally to WAITING_FOR_APPROVAL, then simulate interruption into PAUSED
    # after approval decision was already recorded in SQLite before graph resumed (crash recovery).
    with TrustTraceAppContext(
        db_path=db_path,
        provider=MockProvider(propose_case_note=True),
    ) as ctx1:
        created = ctx1.investigation_service.create_investigation(
            investigator,
            invoice_id="INV-1047",
            user_request="Investigate INV-1047",
        )
        run_id = created.run_id
        paused_waiting = ctx1.investigation_service.execute_investigation(investigator, run_id)
        assert paused_waiting.status == InvestigationStatus.WAITING_FOR_APPROVAL
        prior_tool_count = paused_waiting.tool_call_count
        prior_snapshot = ctx1.investigation_service.get_investigation_status(run_id)
        prior_steps = list(prior_snapshot.completed_steps)

        pending = ctx1.approval_service.get_pending_approvals(reviewer, run_id=run_id)
        approval_id = pending.items[0].approval_id
        # Approve & execute DB write without resuming graph yet, then transition run to PAUSED
        # to simulate an unexpected interruption between execution and graph resumption.
        ctx1.approval_service.approve_case_note(
            reviewer,
            approval_id,
            decision_reason="Approved before simulated worker interruption.",
            resume_run=False,
        )
        ctx1.investigation_repo.update_execution(
            paused_waiting.model_copy(update={"status": InvestigationStatus.PAUSED})
        )

    # Restarted app context must recover from persisted checkpoint without duplicating writes.
    with TrustTraceAppContext(
        db_path=db_path,
        provider=MockProvider(propose_case_note=True),
    ) as ctx2:
        status_snapshot = ctx2.investigation_service.get_investigation_status(run_id)
        assert status_snapshot.status == InvestigationStatus.PAUSED
        assert status_snapshot.approval_status == ApprovalStatus.APPROVED

        resumed = ctx2.investigation_service.resume_investigation(reviewer, run_id)
        assert resumed.status == InvestigationStatus.COMPLETED
        assert resumed.disposition == InvestigationDisposition.DISCREPANCY_FOUND
        assert resumed.tool_call_count == prior_tool_count
        resumed_snapshot = ctx2.investigation_service.get_investigation_status(run_id)
        for step in prior_steps:
            assert step in resumed_snapshot.completed_steps
        assert len(ctx2.approval_service.get_case_notes(resumed.case_id)) == 1
        assert ctx2.investigation_repo.get_active_run_lock() is None
