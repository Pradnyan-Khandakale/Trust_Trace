"""Repository for cases, investigations, and persistent active-run lock (DATABASE.md §6.1, §6.2, §6.7)."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime

from trusttrace.domain.enums import (
    ApplicationRole,
    ErrorCode,
    InvestigationDisposition,
    InvestigationStatus,
)
from trusttrace.domain.exceptions import (
    InvalidStateTransitionError,
    RecordNotFoundError,
    TrustTraceError,
)
from trusttrace.domain.models.investigation import (
    InvestigationCase,
    InvestigationExecution,
    InvestigationPlan,
    InvestigationReport,
)
from trusttrace.infrastructure.database.connection import transaction
from trusttrace.infrastructure.database.repositories._helpers import (
    DEFAULT_PAGE,
    DEFAULT_PAGE_SIZE,
    Page,
    build_page,
    translate_sqlite_error,
    validate_pagination,
    validate_sort,
)
from trusttrace.utils.datetime_utils import format_utc_iso, parse_utc_iso, utc_now

ACTIVE_LOCK_STATUSES: frozenset[InvestigationStatus] = frozenset(
    {
        InvestigationStatus.CREATED,
        InvestigationStatus.PLANNING,
        InvestigationStatus.RUNNING,
        InvestigationStatus.WAITING_FOR_APPROVAL,
        InvestigationStatus.PAUSED,
    }
)

INVESTIGATION_SORT_COLUMNS: dict[str, str] = {
    "created_at": "i.created_at",
    "updated_at": "i.updated_at",
    "status": "i.status",
}


@dataclass(frozen=True)
class ActiveRunLock:
    """Singleton active-run lock state (DATABASE.md §6.7)."""

    lock_id: int
    run_id: str
    acquired_at: datetime
    heartbeat_at: datetime


class InvestigationRepository:
    """Typed SQLite repository for cases, investigations, and active_run_lock."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    @staticmethod
    def _row_to_case(row: sqlite3.Row) -> InvestigationCase:
        return InvestigationCase(
            case_id=row["case_id"],
            invoice_id=row["invoice_id"],
            created_at=parse_utc_iso(row["created_at"]),
            created_by_role=ApplicationRole(row["created_by_role"]),
            created_by_label=row["created_by_label"],
        )

    @staticmethod
    def _row_to_execution(row: sqlite3.Row) -> InvestigationExecution:
        plan = (
            InvestigationPlan.model_validate_json(row["plan_json"])
            if row["plan_json"] is not None
            else None
        )
        final_report = (
            InvestigationReport.model_validate_json(row["final_report_json"])
            if row["final_report_json"] is not None
            else None
        )
        return InvestigationExecution(
            run_id=row["run_id"],
            case_id=row["case_id"],
            invoice_id=row["invoice_id"] if "invoice_id" in row.keys() else None,
            user_request=row["user_request"],
            status=InvestigationStatus(row["status"]),
            disposition=(
                InvestigationDisposition(row["disposition"])
                if row["disposition"] is not None
                else None
            ),
            current_step=row["current_step"],
            plan=plan,
            final_report=final_report,
            tool_call_count=int(row["tool_call_count"]),
            replan_count=int(row["replan_count"]),
            last_error_code=(
                ErrorCode(row["last_error_code"])
                if row["last_error_code"] is not None
                else None
            ),
            last_error_message=row["last_error_message"],
            created_at=parse_utc_iso(row["created_at"]),
            started_at=parse_utc_iso(row["started_at"]) if row["started_at"] is not None else None,
            updated_at=parse_utc_iso(row["updated_at"]),
            completed_at=(
                parse_utc_iso(row["completed_at"]) if row["completed_at"] is not None else None
            ),
        )

    def create_case_and_investigation(
        self,
        case: InvestigationCase,
        execution: InvestigationExecution,
        *,
        acquire_lock: bool = True,
    ) -> InvestigationExecution:
        """Atomically create case, investigation, and optional singleton active-run lock."""
        if execution.case_id != case.case_id:
            raise ValueError("InvestigationExecution.case_id must match InvestigationCase.case_id.")

        plan_json = execution.plan.model_dump_json() if execution.plan is not None else None
        report_json = (
            execution.final_report.model_dump_json()
            if execution.final_report is not None
            else None
        )

        try:
            with transaction(self._conn):
                if acquire_lock:
                    existing_lock = self.get_active_run_lock()
                    if existing_lock is not None:
                        raise TrustTraceError(
                            f"Cannot start investigation: run '{existing_lock.run_id}' is currently active.",
                            error_code=ErrorCode.ACTIVE_RUN_EXISTS,
                            details={"active_run_id": existing_lock.run_id},
                        )

                self._conn.execute(
                    """
                    INSERT INTO cases (
                        case_id, invoice_id, created_at, created_by_role, created_by_label
                    )
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        case.case_id,
                        case.invoice_id,
                        format_utc_iso(case.created_at),
                        case.created_by_role.value,
                        case.created_by_label,
                    ),
                )
                self._conn.execute(
                    """
                    INSERT INTO investigations (
                        run_id, case_id, user_request, status, disposition, current_step,
                        plan_json, final_report_json, tool_call_count, replan_count,
                        last_error_code, last_error_message, created_at, started_at,
                        updated_at, completed_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        execution.run_id,
                        execution.case_id,
                        execution.user_request,
                        execution.status.value,
                        execution.disposition.value if execution.disposition is not None else None,
                        execution.current_step,
                        plan_json,
                        report_json,
                        execution.tool_call_count,
                        execution.replan_count,
                        execution.last_error_code.value if execution.last_error_code is not None else None,
                        execution.last_error_message,
                        format_utc_iso(execution.created_at),
                        format_utc_iso(execution.started_at) if execution.started_at is not None else None,
                        format_utc_iso(execution.updated_at),
                        format_utc_iso(execution.completed_at) if execution.completed_at is not None else None,
                    ),
                )

                if acquire_lock:
                    self.acquire_run_lock(execution.run_id, now=execution.created_at)

            created = self.get_by_run_id(execution.run_id)
            assert created is not None
            return created
        except TrustTraceError:
            raise
        except sqlite3.Error as exc:
            raise translate_sqlite_error(exc, "InvestigationRepository.create_case_and_investigation") from exc

    def get_case(self, case_id: str) -> InvestigationCase | None:
        """Retrieve a case by case_id, or None when absent."""
        row = self._conn.execute(
            """
            SELECT case_id, invoice_id, created_at, created_by_role, created_by_label
            FROM cases
            WHERE case_id = ?
            """,
            (case_id,),
        ).fetchone()
        return self._row_to_case(row) if row is not None else None

    def get_by_run_id(self, run_id: str) -> InvestigationExecution | None:
        """Retrieve an investigation execution joined with its case invoice_id."""
        row = self._conn.execute(
            """
            SELECT i.run_id, i.case_id, c.invoice_id, i.user_request, i.status, i.disposition,
                   i.current_step, i.plan_json, i.final_report_json, i.tool_call_count,
                   i.replan_count, i.last_error_code, i.last_error_message, i.created_at,
                   i.started_at, i.updated_at, i.completed_at
            FROM investigations i
            JOIN cases c ON c.case_id = i.case_id
            WHERE i.run_id = ?
            """,
            (run_id,),
        ).fetchone()
        return self._row_to_execution(row) if row is not None else None

    def get_by_case_id(self, case_id: str) -> InvestigationExecution | None:
        """Retrieve the investigation execution associated with a case_id."""
        row = self._conn.execute(
            """
            SELECT i.run_id, i.case_id, c.invoice_id, i.user_request, i.status, i.disposition,
                   i.current_step, i.plan_json, i.final_report_json, i.tool_call_count,
                   i.replan_count, i.last_error_code, i.last_error_message, i.created_at,
                   i.started_at, i.updated_at, i.completed_at
            FROM investigations i
            JOIN cases c ON c.case_id = i.case_id
            WHERE i.case_id = ?
            """,
            (case_id,),
        ).fetchone()
        return self._row_to_execution(row) if row is not None else None

    def update_execution(self, execution: InvestigationExecution) -> InvestigationExecution:
        """Persist updated execution state, validated plan, and validated final report."""
        plan_json = execution.plan.model_dump_json() if execution.plan is not None else None
        report_json = (
            execution.final_report.model_dump_json()
            if execution.final_report is not None
            else None
        )
        try:
            with transaction(self._conn):
                cursor = self._conn.execute(
                    """
                    UPDATE investigations
                    SET status = ?,
                        disposition = ?,
                        current_step = ?,
                        plan_json = ?,
                        final_report_json = ?,
                        tool_call_count = ?,
                        replan_count = ?,
                        last_error_code = ?,
                        last_error_message = ?,
                        started_at = ?,
                        updated_at = ?,
                        completed_at = ?
                    WHERE run_id = ?
                    """,
                    (
                        execution.status.value,
                        execution.disposition.value if execution.disposition is not None else None,
                        execution.current_step,
                        plan_json,
                        report_json,
                        execution.tool_call_count,
                        execution.replan_count,
                        execution.last_error_code.value if execution.last_error_code is not None else None,
                        execution.last_error_message,
                        format_utc_iso(execution.started_at) if execution.started_at is not None else None,
                        format_utc_iso(execution.updated_at),
                        format_utc_iso(execution.completed_at) if execution.completed_at is not None else None,
                        execution.run_id,
                    ),
                )
                if cursor.rowcount == 0:
                    raise RecordNotFoundError(
                        f"Investigation run '{execution.run_id}' was not found.",
                        details={"run_id": execution.run_id},
                    )
            updated = self.get_by_run_id(execution.run_id)
            assert updated is not None
            return updated
        except TrustTraceError:
            raise
        except sqlite3.Error as exc:
            raise translate_sqlite_error(exc, "InvestigationRepository.update_execution") from exc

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
        """List paginated investigation runs with allowlisted sorting and filters."""
        page, page_size, offset = validate_pagination(page, page_size)
        order_col, order_dir = validate_sort(sort_by, sort_order, INVESTIGATION_SORT_COLUMNS)

        clauses: list[str] = []
        params: list[object] = []

        if status is not None:
            clauses.append("i.status = ?")
            params.append(status.value)
        if invoice_id is not None:
            clauses.append("c.invoice_id = ?")
            params.append(invoice_id)
        if case_id is not None:
            clauses.append("i.case_id = ?")
            params.append(case_id)
        if date_from is not None:
            clauses.append("i.created_at >= ?")
            params.append(format_utc_iso(date_from))
        if date_to is not None:
            clauses.append("i.created_at <= ?")
            params.append(format_utc_iso(date_to))

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        total_row = self._conn.execute(
            f"""
            SELECT COUNT(*) AS cnt
            FROM investigations i
            JOIN cases c ON c.case_id = i.case_id
            {where_sql}
            """,
            params,
        ).fetchone()
        total_items = int(total_row["cnt"]) if total_row is not None else 0

        rows = self._conn.execute(
            f"""
            SELECT i.run_id, i.case_id, c.invoice_id, i.user_request, i.status, i.disposition,
                   i.current_step, i.plan_json, i.final_report_json, i.tool_call_count,
                   i.replan_count, i.last_error_code, i.last_error_message, i.created_at,
                   i.started_at, i.updated_at, i.completed_at
            FROM investigations i
            JOIN cases c ON c.case_id = i.case_id
            {where_sql}
            ORDER BY {order_col} {order_dir}, i.run_id ASC
            LIMIT ? OFFSET ?
            """,
            [*params, page_size, offset],
        ).fetchall()
        return build_page([self._row_to_execution(r) for r in rows], page, page_size, total_items)

    def count_by_status(self) -> dict[InvestigationStatus, int]:
        """Return investigation counts grouped by InvestigationStatus."""
        rows = self._conn.execute(
            "SELECT status, COUNT(*) AS cnt FROM investigations GROUP BY status"
        ).fetchall()
        counts = {status: 0 for status in InvestigationStatus}
        for row in rows:
            counts[InvestigationStatus(row["status"])] = int(row["cnt"])
        return counts

    def get_active_run_lock(self) -> ActiveRunLock | None:
        """Return the active-run lock record if held, or None."""
        row = self._conn.execute(
            "SELECT lock_id, run_id, acquired_at, heartbeat_at FROM active_run_lock WHERE lock_id = 1"
        ).fetchone()
        if row is None:
            return None
        return ActiveRunLock(
            lock_id=int(row["lock_id"]),
            run_id=row["run_id"],
            acquired_at=parse_utc_iso(row["acquired_at"]),
            heartbeat_at=parse_utc_iso(row["heartbeat_at"]),
        )

    def acquire_run_lock(self, run_id: str, *, now: datetime | None = None) -> ActiveRunLock:
        """Acquire the singleton active-run lock for an eligible active investigation."""
        execution = self.get_by_run_id(run_id)
        if execution is None:
            raise RecordNotFoundError(
                f"Cannot acquire lock for unknown investigation run '{run_id}'.",
                details={"run_id": run_id},
            )
        if execution.status not in ACTIVE_LOCK_STATUSES:
            raise InvalidStateTransitionError(
                f"Run '{run_id}' with status {execution.status.value} cannot hold the active lock.",
                details={"run_id": run_id, "status": execution.status.value},
            )

        ts = format_utc_iso(now or utc_now())
        try:
            with transaction(self._conn):
                existing = self.get_active_run_lock()
                if existing is not None:
                    raise TrustTraceError(
                        f"Active run lock is already held by run '{existing.run_id}'.",
                        error_code=ErrorCode.ACTIVE_RUN_EXISTS,
                        details={"active_run_id": existing.run_id},
                    )
                self._conn.execute(
                    """
                    INSERT INTO active_run_lock (lock_id, run_id, acquired_at, heartbeat_at)
                    VALUES (1, ?, ?, ?)
                    """,
                    (run_id, ts, ts),
                )
            lock = self.get_active_run_lock()
            assert lock is not None
            return lock
        except TrustTraceError:
            raise
        except sqlite3.Error as exc:
            raise translate_sqlite_error(exc, "InvestigationRepository.acquire_run_lock") from exc

    def refresh_run_lock(self, run_id: str, *, now: datetime | None = None) -> ActiveRunLock:
        """Update heartbeat_at for the run currently holding the singleton lock."""
        ts = format_utc_iso(now or utc_now())
        try:
            with transaction(self._conn):
                cursor = self._conn.execute(
                    "UPDATE active_run_lock SET heartbeat_at = ? WHERE lock_id = 1 AND run_id = ?",
                    (ts, run_id),
                )
                if cursor.rowcount == 0:
                    raise InvalidStateTransitionError(
                        f"Run '{run_id}' does not own the active run lock.",
                        details={"run_id": run_id},
                    )
            lock = self.get_active_run_lock()
            assert lock is not None
            return lock
        except TrustTraceError:
            raise
        except sqlite3.Error as exc:
            raise translate_sqlite_error(exc, "InvestigationRepository.refresh_run_lock") from exc

    def release_run_lock(self, run_id: str) -> bool:
        """Release the singleton active-run lock held by run_id."""
        try:
            with transaction(self._conn):
                cursor = self._conn.execute(
                    "DELETE FROM active_run_lock WHERE lock_id = 1 AND run_id = ?",
                    (run_id,),
                )
            return cursor.rowcount > 0
        except sqlite3.Error as exc:
            raise translate_sqlite_error(exc, "InvestigationRepository.release_run_lock") from exc

    def recover_stale_run_lock(self, *, allow_paused_recovery: bool = False) -> str | None:
        """Inspect active_run_lock against investigation state before controlled release.

        Never blindly deletes a lock for an investigation waiting on approval or actively running.
        Returns the released run_id if released, or None when no lock exists.
        """
        lock = self.get_active_run_lock()
        if lock is None:
            return None

        execution = self.get_by_run_id(lock.run_id)
        if execution is None:
            self.release_run_lock(lock.run_id)
            return lock.run_id

        if execution.status == InvestigationStatus.WAITING_FOR_APPROVAL:
            raise InvalidStateTransitionError(
                f"Cannot release lock for run '{lock.run_id}' while WAITING_FOR_APPROVAL.",
                details={"run_id": lock.run_id, "status": execution.status.value},
            )

        if execution.status not in ACTIVE_LOCK_STATUSES:
            self.release_run_lock(lock.run_id)
            return lock.run_id

        if allow_paused_recovery and execution.status in {
            InvestigationStatus.PAUSED,
            InvestigationStatus.CREATED,
            InvestigationStatus.PLANNING,
            InvestigationStatus.RUNNING,
        }:
            now = utc_now()
            recovered = execution.model_copy(
                update={
                    "status": InvestigationStatus.PAUSED,
                    "updated_at": now,
                }
            )
            with transaction(self._conn):
                self.update_execution(recovered)
                self.release_run_lock(lock.run_id)
            return lock.run_id

        raise InvalidStateTransitionError(
            f"Run '{lock.run_id}' is still in active status {execution.status.value}.",
            details={"run_id": lock.run_id, "status": execution.status.value},
        )
