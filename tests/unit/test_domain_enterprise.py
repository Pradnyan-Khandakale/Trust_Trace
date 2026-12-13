"""Unit tests for enterprise domain models, Decimal rules, and deterministic helpers."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from trusttrace.domain.enums import InvoiceStatus, PolicyStatus, PurchaseOrderStatus, VendorRiskStatus, VendorStatus
from trusttrace.domain.exceptions import DomainValidationError
from trusttrace.domain.models import (
    Invoice,
    InvoiceVariance,
    PolicyEvaluationResult,
    ProcurementPolicy,
    PurchaseOrder,
    Vendor,
)
from trusttrace.domain.policies import calculate_monetary_variance, is_variance_within_tolerance


def test_valid_enterprise_models_and_roundtrip_serialization() -> None:
    """Valid enterprise models construct cleanly and preserve Decimal precision across JSON round-trip."""
    vendor = Vendor(
        vendor_id="VEN-001",
        vendor_name="Acme Industrial Supplies",
        vendor_status=VendorStatus.ACTIVE,
        risk_status=VendorRiskStatus.LOW,
        registered_date="2024-01-15",
    )
    po = PurchaseOrder(
        po_id="PO-2091",
        vendor_id="VEN-001",
        po_amount="12000.00",
        currency_code="INR",
        status=PurchaseOrderStatus.OPEN,
        tolerance_percentage="2.50",
        description="Annual server hardware order",
    )
    invoice = Invoice(
        invoice_id="INV-1047",
        vendor_id="VEN-001",
        po_id="PO-2091",
        invoice_date=date(2026, 12, 1),
        due_date="2026-12-31",
        invoice_amount="12500.05",
        currency_code="INR",
        status=InvoiceStatus.BLOCKED,
        description="Hardware batch invoice",
    )
    policy = ProcurementPolicy(
        policy_record_id="POL-REC-001",
        policy_id="POL-001",
        policy_name="Invoice Tolerance Policy",
        policy_version="1.0",
        policy_text="Invoices exceeding PO tolerance must be escalated.",
        effective_date="2025-01-01",
        status=PolicyStatus.ACTIVE,
    )

    assert invoice.invoice_amount == Decimal("12500.05")
    assert po.tolerance_percentage == Decimal("2.50")

    reloaded_invoice = Invoice.model_validate_json(invoice.model_dump_json())
    assert reloaded_invoice == invoice
    assert reloaded_invoice.invoice_amount == Decimal("12500.05")
    assert vendor.vendor_status is VendorStatus.ACTIVE
    assert policy.status is PolicyStatus.ACTIVE


@pytest.mark.parametrize(
    "bad_amount",
    [12500.0, -1, "-0.01", "not-a-number", "", True, "NaN", "Infinity"],
)
def test_invoice_rejects_float_negative_and_invalid_amounts(bad_amount: object) -> None:
    """Monetary fields reject binary floats, negatives, booleans, and non-finite strings."""
    with pytest.raises(ValidationError):
        Invoice(
            invoice_id="INV-1047",
            vendor_id="VEN-001",
            po_id="PO-2091",
            invoice_date="2026-12-01",
            invoice_amount=bad_amount,  # type: ignore[arg-type]
            currency_code="INR",
            status=InvoiceStatus.PENDING,
        )


@pytest.mark.parametrize("bad_currency", ["inr", "US", "USDD", "123", ""])
def test_currency_code_validation(bad_currency: str) -> None:
    """Currency codes must be three uppercase ASCII letters."""
    with pytest.raises(ValidationError):
        PurchaseOrder(
            po_id="PO-2091",
            vendor_id="VEN-001",
            po_amount="1000.00",
            currency_code=bad_currency,
            status=PurchaseOrderStatus.OPEN,
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("invoice_id", "BAD-1047"),
        ("invoice_id", "INV 1047"),
        ("vendor_id", "V-001"),
        ("po_id", "ORDER-1"),
        ("invoice_date", "2026-13-45"),
        ("due_date", "not-a-date"),
    ],
)
def test_invalid_identifiers_and_dates_rejected(field: str, value: str) -> None:
    """Invalid business ID formats and ISO calendar dates are rejected."""
    payload: dict[str, object] = {
        "invoice_id": "INV-1047",
        "vendor_id": "VEN-001",
        "po_id": "PO-2091",
        "invoice_date": "2026-12-01",
        "due_date": "2026-12-30",
        "invoice_amount": "100.00",
        "currency_code": "INR",
        "status": InvoiceStatus.PENDING,
    }
    payload[field] = value
    with pytest.raises(ValidationError):
        Invoice(**payload)  # type: ignore[arg-type]


def test_purchase_order_tolerance_bounds() -> None:
    """Tolerance percentage must be between 0 and 100 inclusive."""
    with pytest.raises(ValidationError):
        PurchaseOrder(
            po_id="PO-2091",
            vendor_id="VEN-001",
            po_amount="1000.00",
            currency_code="INR",
            status=PurchaseOrderStatus.OPEN,
            tolerance_percentage="105.0",
        )


def test_monetary_variance_and_tolerance_helpers() -> None:
    """Deterministic variance handles precision, zero denominator, and currency mismatch."""
    var_amt, var_pct = calculate_monetary_variance(
        Decimal("12500.00"),
        "INR",
        Decimal("12000.00"),
        "INR",
    )
    assert var_amt == Decimal("500.00")
    assert var_pct == Decimal("4.1667")
    assert not is_variance_within_tolerance(var_pct, Decimal("2.00"))
    assert is_variance_within_tolerance(Decimal("-1.50"), Decimal("2.00"))

    zero_amt, zero_pct = calculate_monetary_variance(
        Decimal("100.00"),
        "USD",
        Decimal("0.00"),
        "USD",
    )
    assert zero_amt == Decimal("100.00")
    assert zero_pct is None

    variance_model = InvoiceVariance(
        invoice_id="INV-1047",
        po_id="PO-2091",
        invoice_amount="100.00",
        po_amount="0.00",
        variance_amount=zero_amt,
        variance_percentage=zero_pct,
        currency_code="USD",
        calculation_status="ZERO_DENOMINATOR",
    )
    assert variance_model.variance_percentage is None

    with pytest.raises(DomainValidationError, match="Currency mismatch"):
        calculate_monetary_variance(Decimal("100.00"), "USD", Decimal("100.00"), "INR")


def test_policy_evaluation_result_validation() -> None:
    """PolicyEvaluationResult validates tolerance and requires non-empty reason."""
    result = PolicyEvaluationResult(
        applicable_policy_ids=["POL-001"],
        policy_versions=["1.0"],
        tolerance_percentage="2.00",
        variance_percentage="4.1667",
        within_tolerance=False,
        violation_detected=True,
        reason="Variance of 4.1667% exceeds 2.00% PO tolerance.",
    )
    assert result.violation_detected is True

    with pytest.raises(ValidationError):
        PolicyEvaluationResult(reason="   ")
