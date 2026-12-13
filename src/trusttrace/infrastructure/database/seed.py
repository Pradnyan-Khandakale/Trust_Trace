"""Idempotent, schema-validated synthetic data seeding for TrustTrace (DATABASE.md §16)."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError as PydanticValidationError

from trusttrace.domain.exceptions import DomainValidationError
from trusttrace.domain.models.invoice import Invoice
from trusttrace.domain.models.policy import ProcurementPolicy
from trusttrace.domain.models.purchase_order import PurchaseOrder
from trusttrace.domain.models.vendor import Vendor
from trusttrace.infrastructure.database.connection import managed_connection
from trusttrace.infrastructure.database.initialize import initialize_database, verify_database_integrity
from trusttrace.infrastructure.database.repositories.invoice_repository import InvoiceRepository
from trusttrace.infrastructure.database.repositories.policy_repository import PolicyRepository
from trusttrace.infrastructure.database.repositories.purchase_order_repository import (
    PurchaseOrderRepository,
)
from trusttrace.infrastructure.database.repositories.vendor_repository import VendorRepository

DEFAULT_SYNTHETIC_DIR = Path(__file__).resolve().parents[4] / "data" / "synthetic"


@dataclass(frozen=True)
class EntitySeedReport:
    """Per-entity counts produced by a seeding run."""

    loaded: int
    affected: int
    skipped: int


@dataclass(frozen=True)
class SeedSummary:
    """Complete summary returned by seed_synthetic_data."""

    vendors: EntitySeedReport
    purchase_orders: EntitySeedReport
    invoices: EntitySeedReport
    policies: EntitySeedReport
    update_existing: bool


def _read_csv_rows(csv_path: Path) -> list[dict[str, str]]:
    """Read UTF-8 CSV rows into normalized string dictionaries."""
    if not csv_path.is_file():
        raise FileNotFoundError(f"Synthetic seed file not found: {csv_path}")
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return [{k: (v if v is not None else "") for k, v in row.items()} for row in reader]


def _validate_rows(rows: list[dict[str, str]], model_cls: type, source_name: str) -> list:
    """Validate every CSV row against its Pydantic domain model before database writes."""
    validated = []
    for idx, row in enumerate(rows, start=2):
        cleaned = {k: (v if v != "" else None) for k, v in row.items()}
        try:
            validated.append(model_cls.model_validate(cleaned))
        except PydanticValidationError as exc:
            raise DomainValidationError(
                f"Invalid seed record in '{source_name}' at line {idx}: {exc.errors()[0]['msg']}",
                details={"source": source_name, "line": str(idx)},
            ) from exc
    return validated


def seed_synthetic_data(
    *,
    db_path: Path | str | None = None,
    synthetic_dir: Path | None = None,
    update_existing: bool = False,
    confirm_update: bool = False,
) -> SeedSummary:
    """Validate and seed synthetic enterprise CSV records in FK dependency order.

    By default, existing records are preserved (`INSERT OR IGNORE`). Updating existing
    enterprise records requires both `update_existing=True` and `confirm_update=True`
    so seed runs never silently overwrite modified records.
    """
    if update_existing and not confirm_update:
        raise DomainValidationError(
            "Updating existing seed records requires explicit confirm_update=True.",
            details={"field": "confirm_update"},
        )

    data_dir = synthetic_dir or DEFAULT_SYNTHETIC_DIR

    # Validate all CSV files upfront before touching the database.
    vendors = _validate_rows(_read_csv_rows(data_dir / "vendors.csv"), Vendor, "vendors.csv")
    purchase_orders = _validate_rows(
        _read_csv_rows(data_dir / "purchase_orders.csv"), PurchaseOrder, "purchase_orders.csv"
    )
    invoices = _validate_rows(_read_csv_rows(data_dir / "invoices.csv"), Invoice, "invoices.csv")
    policies = _validate_rows(
        _read_csv_rows(data_dir / "policies.csv"), ProcurementPolicy, "policies.csv"
    )

    initialize_database(db_path)

    with managed_connection(db_path) as conn:
        vendor_repo = VendorRepository(conn)
        po_repo = PurchaseOrderRepository(conn)
        invoice_repo = InvoiceRepository(conn)
        policy_repo = PolicyRepository(conn)

        def _apply(records: list, saver: object) -> EntitySeedReport:
            affected = 0
            for item in records:
                if saver(item, update_existing=update_existing):  # type: ignore[operator]
                    affected += 1
            return EntitySeedReport(
                loaded=len(records),
                affected=affected,
                skipped=len(records) - affected,
            )

        # Insert strictly in foreign-key dependency order: vendors -> POs -> invoices -> policies.
        vendor_report = _apply(vendors, vendor_repo.save)
        po_report = _apply(purchase_orders, po_repo.save)
        invoice_report = _apply(invoices, invoice_repo.save)
        policy_report = _apply(policies, policy_repo.save)

        verify_database_integrity(conn)

    return SeedSummary(
        vendors=vendor_report,
        purchase_orders=po_report,
        invoices=invoice_report,
        policies=policy_report,
        update_existing=update_existing,
    )
