"""Repository for synthetic invoice records (DATABASE.md §5.2)."""

from __future__ import annotations

import sqlite3

from trusttrace.domain.enums import InvoiceStatus
from trusttrace.domain.models.invoice import Invoice
from trusttrace.infrastructure.database.connection import transaction
from trusttrace.infrastructure.database.repositories._helpers import (
    DEFAULT_PAGE,
    DEFAULT_PAGE_SIZE,
    Page,
    build_page,
    translate_sqlite_error,
    validate_pagination,
)


class InvoiceRepository:
    """Typed SQLite repository for invoices."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    @staticmethod
    def _row_to_model(row: sqlite3.Row) -> Invoice:
        return Invoice(
            invoice_id=row["invoice_id"],
            vendor_id=row["vendor_id"],
            po_id=row["po_id"],
            invoice_date=row["invoice_date"],
            due_date=row["due_date"],
            invoice_amount=row["invoice_amount"],
            currency_code=row["currency_code"],
            status=InvoiceStatus(row["status"]),
            description=row["description"],
        )

    def save(self, invoice: Invoice, *, update_existing: bool = False) -> bool:
        """Persist an invoice record. Returns True if inserted or updated, False if skipped."""
        due_str = invoice.due_date.isoformat() if invoice.due_date is not None else None
        sql = (
            """
            INSERT INTO invoices (
                invoice_id, vendor_id, po_id, invoice_date, due_date,
                invoice_amount, currency_code, status, description
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(invoice_id) DO UPDATE SET
                vendor_id = excluded.vendor_id,
                po_id = excluded.po_id,
                invoice_date = excluded.invoice_date,
                due_date = excluded.due_date,
                invoice_amount = excluded.invoice_amount,
                currency_code = excluded.currency_code,
                status = excluded.status,
                description = excluded.description
            """
            if update_existing
            else """
            INSERT OR IGNORE INTO invoices (
                invoice_id, vendor_id, po_id, invoice_date, due_date,
                invoice_amount, currency_code, status, description
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """
        )

        try:
            with transaction(self._conn):
                cursor = self._conn.execute(
                    sql,
                    (
                        invoice.invoice_id,
                        invoice.vendor_id,
                        invoice.po_id,
                        invoice.invoice_date.isoformat(),
                        due_str,
                        str(invoice.invoice_amount),
                        invoice.currency_code,
                        invoice.status.value,
                        invoice.description,
                    ),
                )
            return cursor.rowcount > 0
        except sqlite3.Error as exc:
            raise translate_sqlite_error(exc, "InvoiceRepository.save") from exc

    def get_by_id(self, invoice_id: str) -> Invoice | None:
        """Retrieve an invoice by ID, or None if not found."""
        row = self._conn.execute(
            """
            SELECT invoice_id, vendor_id, po_id, invoice_date, due_date,
                   invoice_amount, currency_code, status, description
            FROM invoices
            WHERE invoice_id = ?
            """,
            (invoice_id,),
        ).fetchone()
        return self._row_to_model(row) if row is not None else None

    def list_by_vendor(self, vendor_id: str) -> list[Invoice]:
        """List invoices associated with a vendor."""
        rows = self._conn.execute(
            """
            SELECT invoice_id, vendor_id, po_id, invoice_date, due_date,
                   invoice_amount, currency_code, status, description
            FROM invoices
            WHERE vendor_id = ?
            ORDER BY invoice_id ASC
            """,
            (vendor_id,),
        ).fetchall()
        return [self._row_to_model(row) for row in rows]

    def list_by_po(self, po_id: str) -> list[Invoice]:
        """List invoices referencing a purchase order identifier."""
        rows = self._conn.execute(
            """
            SELECT invoice_id, vendor_id, po_id, invoice_date, due_date,
                   invoice_amount, currency_code, status, description
            FROM invoices
            WHERE po_id = ?
            ORDER BY invoice_id ASC
            """,
            (po_id,),
        ).fetchall()
        return [self._row_to_model(row) for row in rows]

    def list_invoices(
        self,
        *,
        status: InvoiceStatus | None = None,
        page: int = DEFAULT_PAGE,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> Page[Invoice]:
        """Retrieve paginated invoices with optional status filter."""
        page, page_size, offset = validate_pagination(page, page_size)
        where_clause = "WHERE status = ?" if status is not None else ""
        params: list[object] = [status.value] if status is not None else []

        total_row = self._conn.execute(
            f"SELECT COUNT(*) AS cnt FROM invoices {where_clause}",
            params,
        ).fetchone()
        total_items = int(total_row["cnt"]) if total_row is not None else 0

        rows = self._conn.execute(
            f"""
            SELECT invoice_id, vendor_id, po_id, invoice_date, due_date,
                   invoice_amount, currency_code, status, description
            FROM invoices
            {where_clause}
            ORDER BY invoice_id ASC
            LIMIT ? OFFSET ?
            """,
            [*params, page_size, offset],
        ).fetchall()
        return build_page([self._row_to_model(r) for r in rows], page, page_size, total_items)
