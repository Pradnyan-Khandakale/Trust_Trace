"""Repository for synthetic purchase order records (DATABASE.md §5.3)."""

from __future__ import annotations

import sqlite3

from trusttrace.domain.enums import PurchaseOrderStatus
from trusttrace.domain.models.purchase_order import PurchaseOrder
from trusttrace.infrastructure.database.connection import transaction
from trusttrace.infrastructure.database.repositories._helpers import translate_sqlite_error


class PurchaseOrderRepository:
    """Typed SQLite repository for purchase_orders."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    @staticmethod
    def _row_to_model(row: sqlite3.Row) -> PurchaseOrder:
        return PurchaseOrder(
            po_id=row["po_id"],
            vendor_id=row["vendor_id"],
            po_amount=row["po_amount"],
            currency_code=row["currency_code"],
            status=PurchaseOrderStatus(row["status"]),
            tolerance_percentage=row["tolerance_percentage"],
            description=row["description"],
        )

    def save(self, purchase_order: PurchaseOrder, *, update_existing: bool = False) -> bool:
        """Persist a purchase order record. Returns True if inserted or updated, False if skipped."""
        tolerance_str = (
            str(purchase_order.tolerance_percentage)
            if purchase_order.tolerance_percentage is not None
            else None
        )
        sql = (
            """
            INSERT INTO purchase_orders (
                po_id, vendor_id, po_amount, currency_code, status, tolerance_percentage, description
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(po_id) DO UPDATE SET
                vendor_id = excluded.vendor_id,
                po_amount = excluded.po_amount,
                currency_code = excluded.currency_code,
                status = excluded.status,
                tolerance_percentage = excluded.tolerance_percentage,
                description = excluded.description
            """
            if update_existing
            else """
            INSERT OR IGNORE INTO purchase_orders (
                po_id, vendor_id, po_amount, currency_code, status, tolerance_percentage, description
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """
        )

        try:
            with transaction(self._conn):
                cursor = self._conn.execute(
                    sql,
                    (
                        purchase_order.po_id,
                        purchase_order.vendor_id,
                        str(purchase_order.po_amount),
                        purchase_order.currency_code,
                        purchase_order.status.value,
                        tolerance_str,
                        purchase_order.description,
                    ),
                )
            return cursor.rowcount > 0
        except sqlite3.Error as exc:
            raise translate_sqlite_error(exc, "PurchaseOrderRepository.save") from exc

    def get_by_id(self, po_id: str) -> PurchaseOrder | None:
        """Retrieve a purchase order by ID, or None when missing."""
        row = self._conn.execute(
            """
            SELECT po_id, vendor_id, po_amount, currency_code, status, tolerance_percentage, description
            FROM purchase_orders
            WHERE po_id = ?
            """,
            (po_id,),
        ).fetchone()
        return self._row_to_model(row) if row is not None else None

    def list_by_vendor(self, vendor_id: str) -> list[PurchaseOrder]:
        """Retrieve purchase orders associated with a vendor."""
        rows = self._conn.execute(
            """
            SELECT po_id, vendor_id, po_amount, currency_code, status, tolerance_percentage, description
            FROM purchase_orders
            WHERE vendor_id = ?
            ORDER BY po_id ASC
            """,
            (vendor_id,),
        ).fetchall()
        return [self._row_to_model(row) for row in rows]

    def list_all(self) -> list[PurchaseOrder]:
        """List all purchase orders ordered by po_id."""
        rows = self._conn.execute(
            """
            SELECT po_id, vendor_id, po_amount, currency_code, status, tolerance_percentage, description
            FROM purchase_orders
            ORDER BY po_id ASC
            """
        ).fetchall()
        return [self._row_to_model(row) for row in rows]
