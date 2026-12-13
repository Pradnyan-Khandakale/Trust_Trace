"""Repository for versioned procurement policy records (DATABASE.md §5.4)."""

from __future__ import annotations

import sqlite3
from datetime import date

from trusttrace.domain.enums import PolicyStatus
from trusttrace.domain.models.policy import ProcurementPolicy
from trusttrace.infrastructure.database.connection import transaction
from trusttrace.infrastructure.database.repositories._helpers import translate_sqlite_error


class PolicyRepository:
    """Typed SQLite repository for policies."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    @staticmethod
    def _row_to_model(row: sqlite3.Row) -> ProcurementPolicy:
        return ProcurementPolicy(
            policy_record_id=row["policy_record_id"],
            policy_id=row["policy_id"],
            policy_name=row["policy_name"],
            policy_version=row["policy_version"],
            policy_text=row["policy_text"],
            effective_date=row["effective_date"],
            status=PolicyStatus(row["status"]),
        )

    def save(self, policy: ProcurementPolicy, *, update_existing: bool = False) -> bool:
        """Persist a procurement policy version. Returns True if inserted or updated."""
        sql = (
            """
            INSERT INTO policies (
                policy_record_id, policy_id, policy_name, policy_version,
                policy_text, effective_date, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(policy_record_id) DO UPDATE SET
                policy_id = excluded.policy_id,
                policy_name = excluded.policy_name,
                policy_version = excluded.policy_version,
                policy_text = excluded.policy_text,
                effective_date = excluded.effective_date,
                status = excluded.status
            """
            if update_existing
            else """
            INSERT OR IGNORE INTO policies (
                policy_record_id, policy_id, policy_name, policy_version,
                policy_text, effective_date, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """
        )

        try:
            with transaction(self._conn):
                cursor = self._conn.execute(
                    sql,
                    (
                        policy.policy_record_id,
                        policy.policy_id,
                        policy.policy_name,
                        policy.policy_version,
                        policy.policy_text,
                        policy.effective_date.isoformat(),
                        policy.status.value,
                    ),
                )
            return cursor.rowcount > 0
        except sqlite3.Error as exc:
            raise translate_sqlite_error(exc, "PolicyRepository.save") from exc

    def get_by_record_id(self, policy_record_id: str) -> ProcurementPolicy | None:
        """Retrieve a policy record by its unique policy_record_id."""
        row = self._conn.execute(
            """
            SELECT policy_record_id, policy_id, policy_name, policy_version,
                   policy_text, effective_date, status
            FROM policies
            WHERE policy_record_id = ?
            """,
            (policy_record_id,),
        ).fetchone()
        return self._row_to_model(row) if row is not None else None

    def get_by_id_and_version(self, policy_id: str, policy_version: str) -> ProcurementPolicy | None:
        """Retrieve a specific policy version."""
        row = self._conn.execute(
            """
            SELECT policy_record_id, policy_id, policy_name, policy_version,
                   policy_text, effective_date, status
            FROM policies
            WHERE policy_id = ? AND policy_version = ?
            """,
            (policy_id, policy_version),
        ).fetchone()
        return self._row_to_model(row) if row is not None else None

    def search_policies(
        self,
        *,
        topic: str | None = None,
        status: PolicyStatus | None = PolicyStatus.ACTIVE,
        as_of_date: date | None = None,
    ) -> list[ProcurementPolicy]:
        """Search policies by status, effective date, and optional keyword topic."""
        clauses: list[str] = []
        params: list[object] = []

        if status is not None:
            clauses.append("status = ?")
            params.append(status.value)
        if as_of_date is not None:
            clauses.append("effective_date <= ?")
            params.append(as_of_date.isoformat())
        if topic is not None and topic.strip():
            like_pattern = f"%{topic.strip()}%"
            clauses.append("(policy_name LIKE ? OR policy_text LIKE ? OR policy_id LIKE ?)")
            params.extend([like_pattern, like_pattern, like_pattern])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self._conn.execute(
            f"""
            SELECT policy_record_id, policy_id, policy_name, policy_version,
                   policy_text, effective_date, status
            FROM policies
            {where_sql}
            ORDER BY effective_date DESC, policy_id ASC, policy_version DESC
            """,
            params,
        ).fetchall()
        return [self._row_to_model(row) for row in rows]
