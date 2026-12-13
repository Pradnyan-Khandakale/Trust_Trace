"""Repository for chronological tool execution audit events (DATABASE.md §6.4)."""

from __future__ import annotations

import json
import sqlite3

from trusttrace.domain.enums import ErrorCode, ToolExecutionStatus, ToolName
from trusttrace.domain.models.evidence import ToolExecutionEvent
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


class AuditRepository:
    """Typed SQLite repository for tool_events."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    @staticmethod
    def _row_to_model(row: sqlite3.Row) -> ToolExecutionEvent:
        input_summary = json.loads(row["input_summary_json"])
        output_summary = (
            json.loads(row["output_summary_json"])
            if row["output_summary_json"] is not None
            else None
        )
        return ToolExecutionEvent(
            execution_id=row["execution_id"],
            run_id=row["run_id"],
            sequence_no=int(row["sequence_no"]),
            tool_call_no=int(row["tool_call_no"]),
            tool_name=ToolName(row["tool_name"]),
            input_summary=input_summary,
            output_summary=output_summary,
            status=ToolExecutionStatus(row["status"]),
            error_code=ErrorCode(row["error_code"]) if row["error_code"] is not None else None,
            error_message=row["error_message"],
            duration_ms=int(row["duration_ms"]) if row["duration_ms"] is not None else None,
            timestamp=parse_utc_iso(row["timestamp"]),
        )

    def get_next_sequence_no(self, run_id: str) -> int:
        """Return the next positive sequence_no for a given run_id."""
        row = self._conn.execute(
            "SELECT COALESCE(MAX(sequence_no), 0) + 1 AS next_seq FROM tool_events WHERE run_id = ?",
            (run_id,),
        ).fetchone()
        return int(row["next_seq"]) if row is not None else 1

    def record_tool_event(self, event: ToolExecutionEvent) -> ToolExecutionEvent:
        """Append a tool execution event to the investigation audit trail."""
        input_json = json.dumps(event.input_summary, sort_keys=True)
        output_json = (
            json.dumps(event.output_summary, sort_keys=True)
            if event.output_summary is not None
            else None
        )
        try:
            with transaction(self._conn):
                self._conn.execute(
                    """
                    INSERT INTO tool_events (
                        execution_id, run_id, sequence_no, tool_call_no, tool_name,
                        input_summary_json, output_summary_json, status,
                        error_code, error_message, duration_ms, timestamp
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        event.execution_id,
                        event.run_id,
                        event.sequence_no,
                        event.tool_call_no,
                        event.tool_name.value,
                        input_json,
                        output_json,
                        event.status.value,
                        event.error_code.value if event.error_code is not None else None,
                        event.error_message,
                        event.duration_ms,
                        format_utc_iso(event.timestamp),
                    ),
                )
            row = self._conn.execute(
                """
                SELECT execution_id, run_id, sequence_no, tool_call_no, tool_name,
                       input_summary_json, output_summary_json, status,
                       error_code, error_message, duration_ms, timestamp
                FROM tool_events
                WHERE execution_id = ?
                """,
                (event.execution_id,),
            ).fetchone()
            assert row is not None
            return self._row_to_model(row)
        except sqlite3.Error as exc:
            raise translate_sqlite_error(exc, "AuditRepository.record_tool_event") from exc

    def list_tool_events(
        self,
        run_id: str,
        *,
        tool_name: ToolName | None = None,
        status: ToolExecutionStatus | None = None,
        page: int = DEFAULT_PAGE,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> Page[ToolExecutionEvent]:
        """Retrieve chronological tool events for a run ordered by sequence_no."""
        page, page_size, offset = validate_pagination(page, page_size)
        clauses = ["run_id = ?"]
        params: list[object] = [run_id]

        if tool_name is not None:
            clauses.append("tool_name = ?")
            params.append(tool_name.value)
        if status is not None:
            clauses.append("status = ?")
            params.append(status.value)

        where_sql = f"WHERE {' AND '.join(clauses)}"
        total_row = self._conn.execute(
            f"SELECT COUNT(*) AS cnt FROM tool_events {where_sql}",
            params,
        ).fetchone()
        total_items = int(total_row["cnt"]) if total_row is not None else 0

        rows = self._conn.execute(
            f"""
            SELECT execution_id, run_id, sequence_no, tool_call_no, tool_name,
                   input_summary_json, output_summary_json, status,
                   error_code, error_message, duration_ms, timestamp
            FROM tool_events
            {where_sql}
            ORDER BY sequence_no ASC
            LIMIT ? OFFSET ?
            """,
            [*params, page_size, offset],
        ).fetchall()
        return build_page([self._row_to_model(r) for r in rows], page, page_size, total_items)
