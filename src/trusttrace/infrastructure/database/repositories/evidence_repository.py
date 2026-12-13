"""Repository for immutable investigation evidence records (DATABASE.md §6.3)."""

from __future__ import annotations

import json
import sqlite3

from trusttrace.domain.enums import EvidenceSourceType, EvidenceVerificationStatus
from trusttrace.domain.exceptions import RecordNotFoundError
from trusttrace.domain.models.evidence import EvidenceRecord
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


class EvidenceRepository:
    """Typed SQLite repository for evidence_records.

    Note on DATABASE.md §6.3 compatibility:
    `evidence_records` stores the 7 documented columns (`evidence_id`, `run_id`,
    `source_type`, `source_id`, `content_snapshot_json`, `related_step`,
    `retrieved_at`) as an immutable source snapshot. Runtime `verification_status`
    and `tool_name` on `EvidenceRecord` live in LangGraph state / `tool_events`
    and hydrate to their safe defaults (`UNVERIFIED` / `None`) when read from
    `evidence_records` without altering the authoritative snapshot or table schema.
    """

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    @staticmethod
    def _row_to_model(row: sqlite3.Row) -> EvidenceRecord:
        snapshot = json.loads(row["content_snapshot_json"])
        return EvidenceRecord(
            evidence_id=row["evidence_id"],
            run_id=row["run_id"],
            source_type=EvidenceSourceType(row["source_type"]),
            source_id=row["source_id"],
            content_snapshot=snapshot,
            related_step=row["related_step"],
            tool_name=None,
            verification_status=EvidenceVerificationStatus.UNVERIFIED,
            retrieved_at=parse_utc_iso(row["retrieved_at"]),
        )

    def _ensure_source_record_exists(self, source_type: EvidenceSourceType, source_id: str) -> None:
        """Validate polymorphic source_id against its enterprise source table (DATABASE.md §6.3)."""
        if source_type == EvidenceSourceType.INVOICE:
            row = self._conn.execute(
                "SELECT 1 FROM invoices WHERE invoice_id = ? LIMIT 1",
                (source_id,),
            ).fetchone()
        elif source_type == EvidenceSourceType.PURCHASE_ORDER:
            row = self._conn.execute(
                "SELECT 1 FROM purchase_orders WHERE po_id = ? LIMIT 1",
                (source_id,),
            ).fetchone()
        elif source_type == EvidenceSourceType.VENDOR:
            row = self._conn.execute(
                "SELECT 1 FROM vendors WHERE vendor_id = ? LIMIT 1",
                (source_id,),
            ).fetchone()
        elif source_type == EvidenceSourceType.POLICY:
            row = self._conn.execute(
                "SELECT 1 FROM policies WHERE policy_record_id = ? OR policy_id = ? LIMIT 1",
                (source_id, source_id),
            ).fetchone()
        else:
            row = None

        if row is None:
            raise RecordNotFoundError(
                f"Referenced {source_type.value} record '{source_id}' does not exist.",
                details={"source_type": source_type.value, "source_id": source_id},
            )

    def create(
        self,
        evidence: EvidenceRecord,
        *,
        validate_source_exists: bool = True,
    ) -> EvidenceRecord:
        """Persist an immutable evidence snapshot for an investigation run."""
        if validate_source_exists:
            self._ensure_source_record_exists(evidence.source_type, evidence.source_id)

        snapshot_json = json.dumps(evidence.content_snapshot, sort_keys=True)
        try:
            with transaction(self._conn):
                self._conn.execute(
                    """
                    INSERT INTO evidence_records (
                        evidence_id, run_id, source_type, source_id,
                        content_snapshot_json, related_step, retrieved_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        evidence.evidence_id,
                        evidence.run_id,
                        evidence.source_type.value,
                        evidence.source_id,
                        snapshot_json,
                        evidence.related_step,
                        format_utc_iso(evidence.retrieved_at),
                    ),
                )
            stored = self.get_by_id(evidence.run_id, evidence.evidence_id)
            assert stored is not None
            return stored
        except sqlite3.Error as exc:
            raise translate_sqlite_error(exc, "EvidenceRepository.create") from exc

    def get_by_id(self, run_id: str, evidence_id: str) -> EvidenceRecord | None:
        """Retrieve a specific evidence record strictly scoped by run_id (API.md §6.2)."""
        row = self._conn.execute(
            """
            SELECT evidence_id, run_id, source_type, source_id,
                   content_snapshot_json, related_step, retrieved_at
            FROM evidence_records
            WHERE run_id = ? AND evidence_id = ?
            """,
            (run_id, evidence_id),
        ).fetchone()
        return self._row_to_model(row) if row is not None else None

    def list_by_run(
        self,
        run_id: str,
        *,
        source_type: EvidenceSourceType | None = None,
        page: int = DEFAULT_PAGE,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> Page[EvidenceRecord]:
        """List evidence records for a single investigation run ordered by retrieval time."""
        page, page_size, offset = validate_pagination(page, page_size)
        clauses = ["run_id = ?"]
        params: list[object] = [run_id]

        if source_type is not None:
            clauses.append("source_type = ?")
            params.append(source_type.value)

        where_sql = f"WHERE {' AND '.join(clauses)}"
        total_row = self._conn.execute(
            f"SELECT COUNT(*) AS cnt FROM evidence_records {where_sql}",
            params,
        ).fetchone()
        total_items = int(total_row["cnt"]) if total_row is not None else 0

        rows = self._conn.execute(
            f"""
            SELECT evidence_id, run_id, source_type, source_id,
                   content_snapshot_json, related_step, retrieved_at
            FROM evidence_records
            {where_sql}
            ORDER BY retrieved_at ASC, evidence_id ASC
            LIMIT ? OFFSET ?
            """,
            [*params, page_size, offset],
        ).fetchall()
        return build_page([self._row_to_model(r) for r in rows], page, page_size, total_items)
