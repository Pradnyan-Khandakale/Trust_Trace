"""Unit tests for PolicyEngine deterministic policy selection, conflicts, and tolerances."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from trusttrace.domain.enums import InvoiceStatus, PolicyStatus, PurchaseOrderStatus
from trusttrace.domain.models import Invoice, ProcurementPolicy, PurchaseOrder
from trusttrace.infrastructure.database import initialize_database, managed_connection
from trusttrace.infrastructure.database.repositories import PolicyRepository
from trusttrace.services.policy_engine import PolicyEngine


@pytest.fixture
def policy_db(tmp_path: Path) -> Path:
    db_file = tmp_path / "policy_test.db"
    initialize_database(db_file)
    return db_file


def _sample_invoice(
    *,
    amount: str = "10200.00",
    currency: str = "INR",
) -> Invoice:
    return Invoice(
        invoice_id="INV-1047",
        vendor_id="VEN-001",
        po_id="PO-2091",
        invoice_date=date(2026, 11, 12),
        invoice_amount=Decimal(amount),
        currency_code=currency,
        status=InvoiceStatus.BLOCKED,
    )


def _sample_po(
    *,
    amount: str = "10000.00",
    currency: str = "INR",
    tolerance: str | None = "2.00",
    status: PurchaseOrderStatus = PurchaseOrderStatus.OPEN,
) -> PurchaseOrder:
    return PurchaseOrder(
        po_id="PO-2091",
        vendor_id="VEN-001",
        po_amount=Decimal(amount),
        currency_code=currency,
        status=status,
        tolerance_percentage=Decimal(tolerance) if tolerance is not None else None,
    )


def test_active_policy_effective_date_boundaries_and_injected_clock(policy_db: Path) -> None:
    """PolicyEngine selects active policies effective <= injected clock and excludes inactive/future."""
    with managed_connection(policy_db) as conn:
        repo = PolicyRepository(conn)
        repo.save(
            ProcurementPolicy(
                policy_record_id="POL-REC-OLD",
                policy_id="POL-001",
                policy_name="Legacy Policy",
                policy_version="0.9",
                policy_text="Inactive version.",
                effective_date=date(2024, 1, 1),
                status=PolicyStatus.INACTIVE,
            )
        )
        repo.save(
            ProcurementPolicy(
                policy_record_id="POL-REC-CUR",
                policy_id="POL-001",
                policy_name="Current Tolerance Policy",
                policy_version="1.0",
                policy_text="Active tolerance policy.",
                effective_date=date(2025, 6, 1),
                status=PolicyStatus.ACTIVE,
            )
        )
        repo.save(
            ProcurementPolicy(
                policy_record_id="POL-REC-FUT",
                policy_id="POL-002",
                policy_name="Future Policy",
                policy_version="2.0",
                policy_text="Not yet effective.",
                effective_date=date(2027, 1, 1),
                status=PolicyStatus.ACTIVE,
            )
        )

        # Before POL-001 v1.0 effective date -> missing active policy data
        early_engine = PolicyEngine(repo, clock=lambda: date(2025, 5, 31))
        early_res = early_engine.evaluate(_sample_invoice(amount="10000.00"), _sample_po())
        assert early_res.missing_policy_data is True
        assert early_res.applicable_policy_ids == []

        # On exact effective date -> POL-001 v1.0 applies, POL-002 excluded
        active_engine = PolicyEngine(repo, clock=lambda: date(2025, 6, 1))
        boundary_res = active_engine.evaluate(_sample_invoice(amount="10200.00"), _sample_po())
        assert boundary_res.applicable_policy_ids == ["POL-001"]
        assert boundary_res.policy_versions == ["1.0"]
        assert boundary_res.within_tolerance is True
        assert boundary_res.violation_detected is False
        assert boundary_res.variance_percentage == Decimal("2.0000")
        assert boundary_res.tolerance_percentage == Decimal("2.00")


def test_over_tolerance_and_cancelled_po_violations(policy_db: Path) -> None:
    """Over-tolerance discrepancies and cancelled POs trigger violation_detected=True."""
    with managed_connection(policy_db) as conn:
        repo = PolicyRepository(conn)
        repo.save(
            ProcurementPolicy(
                policy_record_id="POL-REC-1",
                policy_id="POL-001",
                policy_name="Invoice Tolerance Policy",
                policy_version="1.0",
                policy_text="Tolerance enforcement.",
                effective_date=date(2025, 1, 1),
                status=PolicyStatus.ACTIVE,
            )
        )
        engine = PolicyEngine(repo, clock=lambda: date(2026, 12, 1))

        over = engine.evaluate(
            _sample_invoice(amount="12500.00"),
            _sample_po(amount="12000.00", tolerance="2.00"),
        )
        assert over.within_tolerance is False
        assert over.violation_detected is True
        assert over.variance_percentage == Decimal("4.1667")
        assert "POL-001 v1.0" in over.reason

        cancelled = engine.evaluate(
            _sample_invoice(amount="10000.00"),
            _sample_po(status=PurchaseOrderStatus.CANCELLED),
        )
        assert cancelled.violation_detected is True
        assert "CANCELLED" in cancelled.reason


def test_conflicting_active_policy_versions_detected(policy_db: Path) -> None:
    """Simultaneously active versions of the same policy_id raise conflict_detected=True."""
    with managed_connection(policy_db) as conn:
        repo = PolicyRepository(conn)
        repo.save(
            ProcurementPolicy(
                policy_record_id="POL-REC-10",
                policy_id="POL-001",
                policy_name="Invoice Tolerance Policy",
                policy_version="1.0",
                policy_text="Version 1.0.",
                effective_date=date(2025, 1, 1),
                status=PolicyStatus.ACTIVE,
            )
        )
        repo.save(
            ProcurementPolicy(
                policy_record_id="POL-REC-11",
                policy_id="POL-001",
                policy_name="Invoice Tolerance Policy",
                policy_version="1.1",
                policy_text="Version 1.1.",
                effective_date=date(2026, 1, 1),
                status=PolicyStatus.ACTIVE,
            )
        )
        engine = PolicyEngine(repo, clock=lambda: date(2026, 12, 1))
        res = engine.evaluate(_sample_invoice(amount="10000.00"), _sample_po())
        assert res.conflict_detected is True
        assert res.within_tolerance is None
        assert res.applicable_policy_ids == ["POL-001", "POL-001"]
        assert set(res.policy_versions) == {"1.1", "1.0"}


def test_missing_tolerance_currency_mismatch_and_zero_po_amount(policy_db: Path) -> None:
    """Missing tolerance, currency mismatch, and zero PO amount mark missing_policy_data=True."""
    with managed_connection(policy_db) as conn:
        repo = PolicyRepository(conn)
        repo.save(
            ProcurementPolicy(
                policy_record_id="POL-REC-1",
                policy_id="POL-001",
                policy_name="Invoice Tolerance Policy",
                policy_version="1.0",
                policy_text="Tolerance enforcement.",
                effective_date=date(2025, 1, 1),
                status=PolicyStatus.ACTIVE,
            )
        )
        engine = PolicyEngine(repo, clock=lambda: date(2026, 12, 1))

        no_tol = engine.evaluate(_sample_invoice(), _sample_po(tolerance=None))
        assert no_tol.missing_policy_data is True
        assert no_tol.within_tolerance is None

        curr_mismatch = engine.evaluate(_sample_invoice(currency="USD"), _sample_po(currency="INR"))
        assert curr_mismatch.missing_policy_data is True
        assert "Currency mismatch" in curr_mismatch.reason

        zero_po = engine.evaluate(_sample_invoice(amount="250.00"), _sample_po(amount="0.00"))
        assert zero_po.missing_policy_data is True
        assert zero_po.variance_percentage is None
