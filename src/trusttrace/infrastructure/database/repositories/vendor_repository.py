"""Repository for synthetic vendor records (DATABASE.md §5.1)."""

from __future__ import annotations

import sqlite3

from trusttrace.domain.enums import VendorRiskStatus, VendorStatus
from trusttrace.domain.models.vendor import Vendor
from trusttrace.infrastructure.database.connection import transaction
from trusttrace.infrastructure.database.repositories._helpers import translate_sqlite_error


class VendorRepository:
    """Typed SQLite repository for vendors."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    @staticmethod
    def _row_to_model(row: sqlite3.Row) -> Vendor:
        return Vendor(
            vendor_id=row["vendor_id"],
            vendor_name=row["vendor_name"],
            vendor_status=VendorStatus(row["vendor_status"]),
            risk_status=VendorRiskStatus(row["risk_status"]) if row["risk_status"] is not None else None,
            registered_date=row["registered_date"],
        )

    def save(self, vendor: Vendor, *, update_existing: bool = False) -> bool:
        """Persist a vendor record. Returns True if inserted or updated, False if skipped."""
        registered_str = vendor.registered_date.isoformat() if vendor.registered_date is not None else None
        risk_str = vendor.risk_status.value if vendor.risk_status is not None else None

        sql = (
            """
            INSERT INTO vendors (vendor_id, vendor_name, vendor_status, risk_status, registered_date)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(vendor_id) DO UPDATE SET
                vendor_name = excluded.vendor_name,
                vendor_status = excluded.vendor_status,
                risk_status = excluded.risk_status,
                registered_date = excluded.registered_date
            """
            if update_existing
            else """
            INSERT OR IGNORE INTO vendors (vendor_id, vendor_name, vendor_status, risk_status, registered_date)
            VALUES (?, ?, ?, ?, ?)
            """
        )

        try:
            with transaction(self._conn):
                cursor = self._conn.execute(
                    sql,
                    (
                        vendor.vendor_id,
                        vendor.vendor_name,
                        vendor.vendor_status.value,
                        risk_str,
                        registered_str,
                    ),
                )
            return cursor.rowcount > 0
        except sqlite3.Error as exc:
            raise translate_sqlite_error(exc, "VendorRepository.save") from exc

    def get_by_id(self, vendor_id: str) -> Vendor | None:
        """Retrieve a vendor by ID, or None if not found."""
        row = self._conn.execute(
            """
            SELECT vendor_id, vendor_name, vendor_status, risk_status, registered_date
            FROM vendors
            WHERE vendor_id = ?
            """,
            (vendor_id,),
        ).fetchone()
        return self._row_to_model(row) if row is not None else None

    def list_all(self, *, status: VendorStatus | None = None) -> list[Vendor]:
        """List vendors ordered by vendor_id, optionally filtered by vendor_status."""
        if status is not None:
            rows = self._conn.execute(
                """
                SELECT vendor_id, vendor_name, vendor_status, risk_status, registered_date
                FROM vendors
                WHERE vendor_status = ?
                ORDER BY vendor_id ASC
                """,
                (status.value,),
            ).fetchall()
        else:
            rows = self._conn.execute(
                """
                SELECT vendor_id, vendor_name, vendor_status, risk_status, registered_date
                FROM vendors
                ORDER BY vendor_id ASC
                """
            ).fetchall()
        return [self._row_to_model(row) for row in rows]
