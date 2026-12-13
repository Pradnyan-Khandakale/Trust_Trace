"""Repository for human approvals and idempotent case-note creation (DATABASE.md §6.5, §6.6)."""

from __future__ import annotations

import sqlite3
from datetime import datetime

from trusttrace.domain.enums import (
    ActionExecutionStatus,
    ActionType,
    ApplicationRole,
    ApprovalStatus,
    ErrorCode,
)
from trusttrace.domain.exceptions import (
    ApprovalError,
    ApprovalRejectedError,
    DuplicateActionError,
    RecordNotFoundError,
    TrustTraceError,
)
from trusttrace.domain.models.approval import (
    ApprovalDecision,
    ApprovalRequest,
    ApprovedActionPayload,
    CaseNote,
)
from trusttrace.domain.policies import (
    check_role_permission,
    compute_action_payload_hash,
    validate_approval_transition,
)
from trusttrace.infrastructure.database.connection import transaction
from trusttrace.infrastructure.database.repositories._helpers import (
    DEFAULT_PAGE,
    DEFAULT_PAGE_SIZE,
    Page,
    build_page,
    translate_sqlite_error,
    validate_pagination,
)
from trusttrace.utils.datetime_utils import format_utc_iso, parse_utc_iso


class ApprovalRepository:
    """Typed SQLite repository for approvals and case_notes."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    @staticmethod
    def _row_to_approval(row: sqlite3.Row) -> ApprovalRequest:
        payload = ApprovedActionPayload.model_validate_json(row["action_payload_json"])
        inv_case_id = payload.case_id
        return ApprovalRequest(
            approval_id=row["approval_id"],
            run_id=row["run_id"],
            case_id=inv_case_id,
            action_type=ActionType(row["action_type"]),
            action_payload=payload,
            action_hash=row["action_hash"],
            idempotency_key=row["idempotency_key"],
            approval_status=ApprovalStatus(row["approval_status"]),
            execution_status=ActionExecutionStatus(row["execution_status"]),
            reviewer_id=row["reviewer_id"],
            reviewer_role=(
                ApplicationRole(row["reviewer_role"])
                if row["reviewer_role"] is not None
                else None
            ),
            reviewer_label=row["reviewer_label"],
            decision_reason=row["decision_reason"],
            created_at=parse_utc_iso(row["created_at"]),
            decided_at=parse_utc_iso(row["decided_at"]) if row["decided_at"] is not None else None,
            executed_at=parse_utc_iso(row["executed_at"]) if row["executed_at"] is not None else None,
            execution_error=row["execution_error"],
        )

    @staticmethod
    def _row_to_case_note(row: sqlite3.Row) -> CaseNote:
        return CaseNote(
            note_id=row["note_id"],
            case_id=row["case_id"],
            run_id=row["run_id"],
            approval_id=row["approval_id"],
            note_content=row["note_content"],
            created_at=parse_utc_iso(row["created_at"]),
        )

    def create_approval(self, approval: ApprovalRequest) -> ApprovalRequest:
        """Persist a new pending approval request with bound payload hash."""
        expected_hash = compute_action_payload_hash(approval.action_type, approval.action_payload)
        if approval.action_hash != expected_hash:
            raise ApprovalError(
                "Approval action_hash does not match canonical payload hash.",
                error_code=ErrorCode.APPROVAL_CONTEXT_MISMATCH,
            )

        payload_json = approval.action_payload.model_dump_json()
        try:
            with transaction(self._conn):
                existing = self.get_by_idempotency_key(approval.idempotency_key)
                if existing is not None:
                    raise DuplicateActionError(
                        f"Approval with idempotency_key '{approval.idempotency_key}' already exists.",
                        details={"approval_id": existing.approval_id},
                    )
                self._conn.execute(
                    """
                    INSERT INTO approvals (
                        approval_id, run_id, action_type, action_payload_json,
                        action_hash, idempotency_key, approval_status, execution_status,
                        reviewer_id, reviewer_role, reviewer_label, decision_reason,
                        created_at, decided_at, executed_at, execution_error
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        approval.approval_id,
                        approval.run_id,
                        approval.action_type.value,
                        payload_json,
                        approval.action_hash,
                        approval.idempotency_key,
                        approval.approval_status.value,
                        approval.execution_status.value,
                        approval.reviewer_id,
                        approval.reviewer_role.value if approval.reviewer_role is not None else None,
                        approval.reviewer_label,
                        approval.decision_reason,
                        format_utc_iso(approval.created_at),
                        format_utc_iso(approval.decided_at) if approval.decided_at is not None else None,
                        format_utc_iso(approval.executed_at) if approval.executed_at is not None else None,
                        approval.execution_error,
                    ),
                )
            created = self.get_by_id(approval.approval_id)
            assert created is not None
            return created
        except TrustTraceError:
            raise
        except sqlite3.Error as exc:
            raise translate_sqlite_error(exc, "ApprovalRepository.create_approval") from exc

    def get_by_id(self, approval_id: str) -> ApprovalRequest | None:
        """Retrieve an approval request by approval_id."""
        row = self._conn.execute(
            """
            SELECT approval_id, run_id, action_type, action_payload_json,
                   action_hash, idempotency_key, approval_status, execution_status,
                   reviewer_id, reviewer_role, reviewer_label, decision_reason,
                   created_at, decided_at, executed_at, execution_error
            FROM approvals
            WHERE approval_id = ?
            """,
            (approval_id,),
        ).fetchone()
        return self._row_to_approval(row) if row is not None else None

    def get_by_idempotency_key(self, idempotency_key: str) -> ApprovalRequest | None:
        """Retrieve an approval request by idempotency_key."""
        row = self._conn.execute(
            """
            SELECT approval_id, run_id, action_type, action_payload_json,
                   action_hash, idempotency_key, approval_status, execution_status,
                   reviewer_id, reviewer_role, reviewer_label, decision_reason,
                   created_at, decided_at, executed_at, execution_error
            FROM approvals
            WHERE idempotency_key = ?
            """,
            (idempotency_key,),
        ).fetchone()
        return self._row_to_approval(row) if row is not None else None

    def list_approvals(
        self,
        *,
        approval_status: ApprovalStatus | None = None,
        run_id: str | None = None,
        page: int = DEFAULT_PAGE,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> Page[ApprovalRequest]:
        """List paginated approval requests filtered by approval_status and/or run_id."""
        page, page_size, offset = validate_pagination(page, page_size)
        clauses: list[str] = []
        params: list[object] = []

        if approval_status is not None:
            clauses.append("approval_status = ?")
            params.append(approval_status.value)
        if run_id is not None:
            clauses.append("run_id = ?")
            params.append(run_id)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        total_row = self._conn.execute(
            f"SELECT COUNT(*) AS cnt FROM approvals {where_sql}",
            params,
        ).fetchone()
        total_items = int(total_row["cnt"]) if total_row is not None else 0

        rows = self._conn.execute(
            f"""
            SELECT approval_id, run_id, action_type, action_payload_json,
                   action_hash, idempotency_key, approval_status, execution_status,
                   reviewer_id, reviewer_role, reviewer_label, decision_reason,
                   created_at, decided_at, executed_at, execution_error
            FROM approvals
            {where_sql}
            ORDER BY created_at DESC, approval_id ASC
            LIMIT ? OFFSET ?
            """,
            [*params, page_size, offset],
        ).fetchall()
        return build_page([self._row_to_approval(r) for r in rows], page, page_size, total_items)

    def record_decision(self, decision: ApprovalDecision) -> ApprovalRequest:
        """Persist an explicit reviewer approval or rejection without executing the write."""
        permission = (
            "approve_case_note"
            if decision.decision == ApprovalStatus.APPROVED
            else "reject_case_note"
        )
        check_role_permission(decision.reviewer_role, permission)

        try:
            with transaction(self._conn):
                existing = self.get_by_id(decision.approval_id)
                if existing is None:
                    raise RecordNotFoundError(
                        f"Approval '{decision.approval_id}' was not found.",
                        error_code=ErrorCode.APPROVAL_NOT_FOUND,
                        details={"approval_id": decision.approval_id},
                    )

                validate_approval_transition(existing.approval_status, decision.decision)
                expected_hash = compute_action_payload_hash(
                    existing.action_type, existing.action_payload
                )
                if existing.action_hash != expected_hash:
                    raise ApprovalError(
                        "Stored approval payload failed hash integrity verification.",
                        error_code=ErrorCode.APPROVAL_CONTEXT_MISMATCH,
                    )

                self._conn.execute(
                    """
                    UPDATE approvals
                    SET approval_status = ?,
                        reviewer_id = ?,
                        reviewer_role = ?,
                        reviewer_label = ?,
                        decision_reason = ?,
                        decided_at = ?
                    WHERE approval_id = ? AND approval_status = 'PENDING'
                    """,
                    (
                        decision.decision.value,
                        decision.reviewer_id,
                        decision.reviewer_role.value,
                        decision.reviewer_label,
                        decision.decision_reason,
                        format_utc_iso(decision.decided_at),
                        decision.approval_id,
                    ),
                )
            updated = self.get_by_id(decision.approval_id)
            assert updated is not None
            return updated
        except TrustTraceError:
            raise
        except sqlite3.Error as exc:
            raise translate_sqlite_error(exc, "ApprovalRepository.record_decision") from exc

    def execute_approved_case_note(
        self,
        approval_id: str,
        note: CaseNote,
    ) -> tuple[ApprovalRequest, CaseNote]:
        """Verify approval and payload hash, create case_note, and mark execution_status=SUCCEEDED."""
        if note.approval_id != approval_id:
            raise ApprovalError(
                "CaseNote.approval_id does not match target approval_id.",
                error_code=ErrorCode.APPROVAL_CONTEXT_MISMATCH,
            )

        try:
            with transaction(self._conn):
                approval = self.get_by_id(approval_id)
                if approval is None:
                    raise RecordNotFoundError(
                        f"Approval '{approval_id}' was not found.",
                        error_code=ErrorCode.APPROVAL_NOT_FOUND,
                    )

                if approval.approval_status == ApprovalStatus.REJECTED:
                    raise ApprovalRejectedError(
                        "Cannot execute case note: approval was rejected.",
                        details={"approval_id": approval_id},
                    )
                if approval.approval_status != ApprovalStatus.APPROVED:
                    raise ApprovalError(
                        "Cannot execute case note before explicit approval.",
                        error_code=ErrorCode.APPROVAL_REQUIRED,
                        details={"approval_id": approval_id},
                    )
                if approval.execution_status == ActionExecutionStatus.SUCCEEDED:
                    raise DuplicateActionError(
                        f"Approval '{approval_id}' has already been executed.",
                        details={"approval_id": approval_id},
                    )

                expected_hash = compute_action_payload_hash(
                    approval.action_type, approval.action_payload
                )
                if approval.action_hash != expected_hash:
                    raise ApprovalError(
                        "Action payload hash mismatch detected prior to execution.",
                        error_code=ErrorCode.APPROVAL_CONTEXT_MISMATCH,
                    )

                if (
                    note.case_id != approval.case_id
                    or note.run_id != approval.run_id
                    or note.note_content != approval.action_payload.note_content
                ):
                    raise ApprovalError(
                        "CaseNote context or content does not match the approved action payload.",
                        error_code=ErrorCode.APPROVAL_CONTEXT_MISMATCH,
                    )

                self._conn.execute(
                    """
                    INSERT INTO case_notes (
                        note_id, case_id, run_id, approval_id, note_content, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        note.note_id,
                        note.case_id,
                        note.run_id,
                        note.approval_id,
                        note.note_content,
                        format_utc_iso(note.created_at),
                    ),
                )
                self._conn.execute(
                    """
                    UPDATE approvals
                    SET execution_status = 'SUCCEEDED',
                        executed_at = ?,
                        execution_error = NULL
                    WHERE approval_id = ?
                    """,
                    (format_utc_iso(note.created_at), approval_id),
                )

            updated_approval = self.get_by_id(approval_id)
            assert updated_approval is not None
            return updated_approval, note
        except TrustTraceError:
            raise
        except sqlite3.Error as exc:
            raise translate_sqlite_error(exc, "ApprovalRepository.execute_approved_case_note") from exc

    def mark_execution_failed(
        self,
        approval_id: str,
        error_message: str,
        executed_at: datetime,
    ) -> ApprovalRequest:
        """Record execution_status=FAILED while keeping approval_status distinct."""
        try:
            with transaction(self._conn):
                cursor = self._conn.execute(
                    """
                    UPDATE approvals
                    SET execution_status = 'FAILED',
                        executed_at = ?,
                        execution_error = ?
                    WHERE approval_id = ? AND approval_status = 'APPROVED'
                    """,
                    (format_utc_iso(executed_at), error_message, approval_id),
                )
                if cursor.rowcount == 0:
                    raise ApprovalError(
                        f"Cannot mark execution failed for approval '{approval_id}'.",
                        error_code=ErrorCode.APPROVAL_CONTEXT_MISMATCH,
                    )
            updated = self.get_by_id(approval_id)
            assert updated is not None
            return updated
        except TrustTraceError:
            raise
        except sqlite3.Error as exc:
            raise translate_sqlite_error(exc, "ApprovalRepository.mark_execution_failed") from exc

    def list_case_notes_by_case(self, case_id: str) -> list[CaseNote]:
        """Return executed case notes associated with a case_id (API.md §8.6)."""
        rows = self._conn.execute(
            """
            SELECT cn.note_id, cn.case_id, cn.run_id, cn.approval_id, cn.note_content, cn.created_at
            FROM case_notes cn
            JOIN approvals a ON a.approval_id = cn.approval_id AND a.run_id = cn.run_id
            WHERE cn.case_id = ?
              AND a.approval_status = 'APPROVED'
              AND a.execution_status = 'SUCCEEDED'
            ORDER BY cn.created_at ASC, cn.note_id ASC
            """,
            (case_id,),
        ).fetchall()
        return [self._row_to_case_note(r) for r in rows]
