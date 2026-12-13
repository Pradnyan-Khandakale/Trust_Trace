"""Integration tests for SQLite schema, migrations, FKs, locking, rollback, and seeding."""

from __future__ import annotations

import subprocess
import sys
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from trusttrace.domain.enums import (
    ApplicationRole,
    ErrorCode,
    InvestigationStatus,
    InvoiceStatus,
    VendorStatus,
)
from trusttrace.domain.exceptions import (
    DomainValidationError,
    InvalidStateTransitionError,
    PersistenceError,
    TrustTraceError,
)
from trusttrace.domain.models import (
    InvestigationCase,
    InvestigationExecution,
    Invoice,
    Vendor,
)
from trusttrace.infrastructure.database import (
    get_applied_migrations,
    initialize_database,
    managed_connection,
    transaction,
)
from trusttrace.infrastructure.database.repositories import (
    InvestigationRepository,
    InvoiceRepository,
    PurchaseOrderRepository,
    VendorRepository,
)
from trusttrace.infrastructure.database.seed import seed_synthetic_data

UTC_NOW = datetime(2026, 12, 14, 11, 0, 0, tzinfo=timezone.utc)

EXPECTED_TABLES = {
    "vendors",
    "purchase_orders",
    "invoices",
    "policies",
    "cases",
    "investigations",
    "evidence_records",
    "tool_events",
    "approvals",
    "case_notes",
    "active_run_lock",
    "evaluation_runs",
    "evaluation_case_results",
    "schema_migrations",
}

EXPECTED_INDEXES = {
    "idx_invoices_vendor_id",
    "idx_invoices_po_id",
    "idx_invoices_status",
    "idx_purchase_orders_vendor_id",
    "idx_policies_status_effective_date",
    "idx_cases_invoice_id",
    "idx_cases_created_at",
    "idx_investigations_status_updated_at",
    "idx_evidence_records_run_id_retrieved_at",
    "idx_tool_events_run_id_timestamp",
    "idx_approvals_run_id",
    "idx_approvals_status_created_at",
    "idx_case_notes_case_id_created_at",
    "idx_evaluation_runs_started_at",
    "idx_evaluation_runs_status_started_at",
    "idx_eval_results_run_status",
    "idx_eval_results_run_category",
    "idx_eval_results_investigation_run_id",
}


def test_fresh_and_repeated_initialization_schema_and_indexes(tmp_path: Path) -> None:
    """Fresh init creates all 14 tables, indexes, and migrations; repeat init is idempotent."""
    db_file = tmp_path / "nested" / "trusttrace.db"
    applied_first = initialize_database(db_file)
    assert [m.version for m in applied_first] == [1, 2]

    # Repeat initialization must not fail or duplicate migrations
    applied_second = initialize_database(db_file)
    assert [m.version for m in applied_second] == [1, 2]

    with managed_connection(db_file) as conn:
        fk_enabled = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        assert fk_enabled == 1

        tables = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        }
        assert tables == EXPECTED_TABLES
        # No LangGraph checkpoint tables created manually
        assert not any("checkpoint" in t for t in tables)

        indexes = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index' AND name LIKE 'idx_%'"
            ).fetchall()
        }
        assert EXPECTED_INDEXES.issubset(indexes)

        # Downgrade protection: higher version in schema_migrations triggers error
        conn.execute(
            "INSERT INTO schema_migrations (version, name, applied_at) VALUES (999, 'future', ?)",
            ("2026-12-14T11:00:00Z",),
        )
    with pytest.raises(PersistenceError, match="downgrade is prohibited"):
        initialize_database(db_file)


def test_foreign_keys_restrict_delete_and_intentional_missing_po(tmp_path: Path) -> None:
    """Foreign keys enforce RESTRICT delete while allowing invoices to reference missing POs."""
    db_file = tmp_path / "fk_test.db"
    initialize_database(db_file)

    with managed_connection(db_file) as conn:
        VendorRepository(conn).save(
            Vendor(
                vendor_id="VEN-001",
                vendor_name="Northwind Logistics Pvt Ltd",
                vendor_status=VendorStatus.ACTIVE,
            )
        )
        # Missing PO reference PO-9901 must succeed without FK error
        inv_repo = InvoiceRepository(conn)
        inv_repo.save(
            Invoice(
                invoice_id="INV-1051",
                vendor_id="VEN-001",
                po_id="PO-9901",
                invoice_date=date(2026, 11, 20),
                invoice_amount=Decimal("6400.00"),
                currency_code="INR",
                status=InvoiceStatus.BLOCKED,
            )
        )
        assert inv_repo.get_by_id("INV-1051") is not None
        assert PurchaseOrderRepository(conn).get_by_id("PO-9901") is None

        # Vendor cannot be deleted while referenced by invoice (ON DELETE RESTRICT)
        with pytest.raises(Exception):
            conn.execute("DELETE FROM vendors WHERE vendor_id = 'VEN-001'")

        # Invoice referencing nonexistent vendor must fail FK constraint
        with pytest.raises(PersistenceError):
            inv_repo.save(
                Invoice(
                    invoice_id="INV-9999",
                    vendor_id="VEN-MISSING",
                    po_id="PO-9901",
                    invoice_date=date(2026, 11, 20),
                    invoice_amount=Decimal("100.00"),
                    currency_code="INR",
                    status=InvoiceStatus.PENDING,
                )
            )


def test_transaction_rollback_preserves_clean_state(tmp_path: Path) -> None:
    """A failure inside transaction() rolls back prior writes atomically."""
    db_file = tmp_path / "tx_test.db"
    initialize_database(db_file)

    with managed_connection(db_file) as conn:
        with pytest.raises(RuntimeError, match="forced failure"):
            with transaction(conn):
                conn.execute(
                    "INSERT INTO vendors (vendor_id, vendor_name, vendor_status) VALUES (?, ?, ?)",
                    ("VEN-TX", "Rollback Vendor", "ACTIVE"),
                )
                raise RuntimeError("forced failure")

        assert VendorRepository(conn).get_by_id("VEN-TX") is None


def test_active_run_lock_acquisition_conflict_and_controlled_recovery(tmp_path: Path) -> None:
    """Singleton active_run_lock enforces one active run and controlled stale recovery."""
    db_file = tmp_path / "lock_test.db"
    initialize_database(db_file)

    with managed_connection(db_file) as conn:
        VendorRepository(conn).save(
            Vendor(vendor_id="VEN-001", vendor_name="Northwind", vendor_status=VendorStatus.ACTIVE)
        )
        InvoiceRepository(conn).save(
            Invoice(
                invoice_id="INV-1001",
                vendor_id="VEN-001",
                po_id="PO-2001",
                invoice_date=date(2026, 11, 1),
                invoice_amount=Decimal("100.00"),
                currency_code="INR",
                status=InvoiceStatus.PENDING,
            )
        )
        inv_repo = InvestigationRepository(conn)

        run1 = inv_repo.create_case_and_investigation(
            InvestigationCase(
                case_id="case-1",
                invoice_id="INV-1001",
                created_at=UTC_NOW,
                created_by_role=ApplicationRole.INVESTIGATOR,
            ),
            InvestigationExecution(
                run_id="run-1",
                case_id="case-1",
                invoice_id="INV-1001",
                user_request="Investigate INV-1001",
                status=InvestigationStatus.RUNNING,
                created_at=UTC_NOW,
                updated_at=UTC_NOW,
            ),
            acquire_lock=True,
        )
        assert inv_repo.get_active_run_lock() is not None

        # Second concurrent run must fail atomically and not leave an orphan case
        with pytest.raises(TrustTraceError) as exc_info:
            inv_repo.create_case_and_investigation(
                InvestigationCase(
                    case_id="case-2",
                    invoice_id="INV-1001",
                    created_at=UTC_NOW,
                    created_by_role=ApplicationRole.INVESTIGATOR,
                ),
                InvestigationExecution(
                    run_id="run-2",
                    case_id="case-2",
                    invoice_id="INV-1001",
                    user_request="Concurrent attempt",
                    status=InvestigationStatus.CREATED,
                    created_at=UTC_NOW,
                    updated_at=UTC_NOW,
                ),
                acquire_lock=True,
            )
        assert exc_info.value.error_code is ErrorCode.ACTIVE_RUN_EXISTS
        assert inv_repo.get_case("case-2") is None

        # WAITING_FOR_APPROVAL blocks blind stale lock removal
        waiting = inv_repo.update_execution(
            run1.model_copy(update={"status": InvestigationStatus.WAITING_FOR_APPROVAL})
        )
        with pytest.raises(InvalidStateTransitionError, match="WAITING_FOR_APPROVAL"):
            inv_repo.recover_stale_run_lock(allow_paused_recovery=True)

        # Transition back to RUNNING and perform controlled recovery
        inv_repo.update_execution(waiting.model_copy(update={"status": InvestigationStatus.RUNNING}))
        released_run_id = inv_repo.recover_stale_run_lock(allow_paused_recovery=True)
        assert released_run_id == "run-1"
        assert inv_repo.get_active_run_lock() is None
        recovered_run = inv_repo.get_by_run_id("run-1")
        assert recovered_run is not None and recovered_run.status is InvestigationStatus.PAUSED


def test_deterministic_idempotent_seeding_and_cli_scripts(tmp_path: Path) -> None:
    """Synthetic CSV seeding loads >=15 invoices, preserves modifications, and supports CLI."""
    db_file = tmp_path / "seed_test.db"

    first = seed_synthetic_data(db_path=db_file)
    assert first.invoices.loaded >= 15
    assert first.invoices.affected == first.invoices.loaded
    assert first.vendors.affected == first.vendors.loaded
    assert first.purchase_orders.affected == first.purchase_orders.loaded
    assert first.policies.affected == first.policies.loaded

    # Second run creates zero duplicates
    second = seed_synthetic_data(db_path=db_file)
    assert second.invoices.affected == 0
    assert second.invoices.skipped == second.invoices.loaded

    # Missing confirm_update blocks update_existing
    with pytest.raises(DomainValidationError, match="confirm_update"):
        seed_synthetic_data(db_path=db_file, update_existing=True, confirm_update=False)

    # Normal seeding does not overwrite modified enterprise data
    with managed_connection(db_file) as conn:
        conn.execute(
            "UPDATE vendors SET vendor_name = 'Custom Modified Name' WHERE vendor_id = 'VEN-001'"
        )
        conn.commit() if conn.in_transaction else None
    seed_synthetic_data(db_path=db_file)
    with managed_connection(db_file) as conn:
        vendor = VendorRepository(conn).get_by_id("VEN-001")
        assert vendor is not None and vendor.vendor_name == "Custom Modified Name"

    # Explicit opt-in update refreshes seed row without deleting DB
    seed_synthetic_data(db_path=db_file, update_existing=True, confirm_update=True)
    with managed_connection(db_file) as conn:
        vendor = VendorRepository(conn).get_by_id("VEN-001")
        assert vendor is not None and vendor.vendor_name == "Northwind Logistics Pvt Ltd"

    # Verify CLI scripts against another isolated temporary database
    cli_db = tmp_path / "cli_seed.db"
    repo_root = Path(__file__).resolve().parents[2]
    init_res = subprocess.run(
        [sys.executable, "scripts/initialize_database.py", "--db-path", str(cli_db)],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert init_res.returncode == 0, init_res.stderr
    seed_res = subprocess.run(
        [sys.executable, "scripts/seed_data.py", "--db-path", str(cli_db)],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert seed_res.returncode == 0, seed_res.stderr
    with managed_connection(cli_db) as conn:
        assert len(get_applied_migrations(conn)) == 2
        assert InvoiceRepository(conn).list_invoices(page=1, page_size=50).total_items >= 15
