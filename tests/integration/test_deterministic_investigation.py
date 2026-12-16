"""Integration tests running deterministic business services over seeded synthetic SQLite data."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from trusttrace.domain.enums import (
    ApplicationRole,
    EvidenceSourceType,
    EvidenceVerificationStatus,
    InvestigationDisposition,
    InvestigationStatus,
)
from trusttrace.domain.models import (
    EvidenceRecord,
    InvestigationCase,
    InvestigationExecution,
    InvestigationReport,
)
from trusttrace.infrastructure.database import initialize_database, managed_connection
from trusttrace.infrastructure.database.repositories import (
    EvidenceRepository,
    InvestigationRepository,
    InvoiceRepository,
    PolicyRepository,
    PurchaseOrderRepository,
    VendorRepository,
)
from trusttrace.infrastructure.database.seed import seed_synthetic_data
from trusttrace.services import (
    DecisionEngine,
    EvidenceVerifier,
    PolicyEngine,
    ReportGenerator,
)

UTC_NOW = datetime(2026, 12, 14, 14, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def seeded_db(tmp_path: Path) -> Path:
    db_file = tmp_path / "integration_services.db"
    initialize_database(db_file)
    seed_synthetic_data(db_path=db_file)
    return db_file


def _run_deterministic_pipeline(
    conn,
    *,
    run_id: str,
    case_id: str,
    invoice_id: str,
) -> InvestigationReport:
    inv_repo = InvoiceRepository(conn)
    po_repo = PurchaseOrderRepository(conn)
    ven_repo = VendorRepository(conn)
    pol_repo = PolicyRepository(conn)
    case_repo = InvestigationRepository(conn)
    ev_repo = EvidenceRepository(conn)

    invoice = inv_repo.get_by_id(invoice_id)
    assert invoice is not None

    case_repo.create_case_and_investigation(
        InvestigationCase(
            case_id=case_id,
            invoice_id=invoice_id,
            created_at=UTC_NOW,
            created_by_role=ApplicationRole.INVESTIGATOR,
        ),
        InvestigationExecution(
            run_id=run_id,
            case_id=case_id,
            invoice_id=invoice_id,
            user_request=f"Investigate {invoice_id}",
            status=InvestigationStatus.RUNNING,
            created_at=UTC_NOW,
            updated_at=UTC_NOW,
        ),
        acquire_lock=False,
    )

    po = po_repo.get_by_id(invoice.po_id)
    vendor = ven_repo.get_by_id(invoice.vendor_id)
    policy_engine = PolicyEngine(pol_repo, clock=lambda: date(2026, 12, 14))
    active_policies, _ = policy_engine.get_applicable_policies()

    ev_repo.create(
        EvidenceRecord(
            evidence_id=f"{run_id}-ev-inv",
            run_id=run_id,
            source_type=EvidenceSourceType.INVOICE,
            source_id=invoice.invoice_id,
            content_snapshot={
                "invoice_id": invoice.invoice_id,
                "vendor_id": invoice.vendor_id,
                "po_id": invoice.po_id,
                "invoice_date": invoice.invoice_date.isoformat(),
                "invoice_amount": str(invoice.invoice_amount),
                "currency_code": invoice.currency_code,
                "status": invoice.status.value,
            },
            related_step="fetch_invoice",
            retrieved_at=UTC_NOW,
        )
    )
    if po is not None:
        ev_repo.create(
            EvidenceRecord(
                evidence_id=f"{run_id}-ev-po",
                run_id=run_id,
                source_type=EvidenceSourceType.PURCHASE_ORDER,
                source_id=po.po_id,
                content_snapshot={
                    "po_id": po.po_id,
                    "vendor_id": po.vendor_id,
                    "po_amount": str(po.po_amount),
                    "currency_code": po.currency_code,
                    "status": po.status.value,
                    "tolerance_percentage": (
                        str(po.tolerance_percentage) if po.tolerance_percentage is not None else None
                    ),
                },
                related_step="fetch_purchase_order",
                retrieved_at=UTC_NOW,
            )
        )
    if vendor is not None:
        ev_repo.create(
            EvidenceRecord(
                evidence_id=f"{run_id}-ev-ven",
                run_id=run_id,
                source_type=EvidenceSourceType.VENDOR,
                source_id=vendor.vendor_id,
                content_snapshot={
                    "vendor_id": vendor.vendor_id,
                    "vendor_name": vendor.vendor_name,
                    "vendor_status": vendor.vendor_status.value,
                    "risk_status": vendor.risk_status.value if vendor.risk_status else None,
                },
                related_step="fetch_vendor",
                retrieved_at=UTC_NOW,
            )
        )
    if active_policies:
        first_pol = active_policies[0]
        ev_repo.create(
            EvidenceRecord(
                evidence_id=f"{run_id}-ev-pol",
                run_id=run_id,
                source_type=EvidenceSourceType.POLICY,
                source_id=first_pol.policy_record_id,
                content_snapshot={
                    "policy_record_id": first_pol.policy_record_id,
                    "policy_id": first_pol.policy_id,
                    "policy_version": first_pol.policy_version,
                    "status": first_pol.status.value,
                },
                related_step="search_policy",
                retrieved_at=UTC_NOW,
            )
        )

    persisted_evidence = ev_repo.list_by_run(run_id, page=1, page_size=20).items
    assert all(e.verification_status is EvidenceVerificationStatus.UNVERIFIED for e in persisted_evidence)

    verifier = EvidenceVerifier(
        invoice_repo=inv_repo,
        purchase_order_repo=po_repo,
        vendor_repo=ven_repo,
        policy_repo=pol_repo,
    )
    verification = verifier.verify(
        run_id=run_id,
        evidence_records=persisted_evidence,
        expected_invoice_id=invoice_id,
    )
    variance = policy_engine.calculate_variance(invoice, po)
    policy_result = policy_engine.evaluate(invoice, po, variance=variance)
    decision = DecisionEngine().decide(
        invoice=invoice,
        purchase_order=po,
        vendor=vendor,
        policy_result=policy_result,
        verification_result=verification,
        variance=variance,
        evidence_records=persisted_evidence,
    )
    return ReportGenerator(clock=lambda: UTC_NOW).generate(
        run_id=run_id,
        case_id=case_id,
        invoice_id=invoice_id,
        decision=decision,
        verification=verification,
        evidence_records=persisted_evidence,
    )


@pytest.mark.parametrize(
    ("invoice_id", "expected_disposition"),
    [
        ("INV-1001", InvestigationDisposition.MATCHED),
        ("INV-1003", InvestigationDisposition.MATCHED),
        ("INV-1047", InvestigationDisposition.DISCREPANCY_FOUND),
        ("INV-1051", InvestigationDisposition.MISSING_EVIDENCE),
        ("INV-1053", InvestigationDisposition.VENDOR_INACTIVE),
        ("INV-1055", InvestigationDisposition.REQUIRES_HUMAN_REVIEW),
        ("INV-1056", InvestigationDisposition.REQUIRES_HUMAN_REVIEW),
        ("INV-1057", InvestigationDisposition.REQUIRES_HUMAN_REVIEW),
        ("INV-1058", InvestigationDisposition.POLICY_VIOLATION),
        ("INV-1059", InvestigationDisposition.DISCREPANCY_FOUND),
    ],
)
def test_end_to_end_deterministic_services_on_synthetic_dataset(
    seeded_db: Path,
    invoice_id: str,
    expected_disposition: InvestigationDisposition,
) -> None:
    """All core synthetic scenarios evaluate deterministically without an LLM."""
    with managed_connection(seeded_db) as conn:
        report = _run_deterministic_pipeline(
            conn,
            run_id=f"run-{invoice_id}",
            case_id=f"case-{invoice_id}",
            invoice_id=invoice_id,
        )

    assert report.disposition is expected_disposition
    assert report.invoice_id == invoice_id
    assert len(report.evidence_references) >= 3
    assert InvestigationReport.model_validate_json(report.model_dump_json()) == report


def test_inv_1047_decimal_precision_in_deterministic_pipeline(seeded_db: Path) -> None:
    """Canonical INV-1047 discrepancy preserves exact Decimal variance (500.00, 4.1667%)."""
    with managed_connection(seeded_db) as conn:
        inv = InvoiceRepository(conn).get_by_id("INV-1047")
        po = PurchaseOrderRepository(conn).get_by_id("PO-2091")
        assert inv is not None and po is not None
        engine = PolicyEngine(PolicyRepository(conn), clock=lambda: date(2026, 12, 14))
        variance = engine.calculate_variance(inv, po)
        assert variance is not None
        assert variance.variance_amount == Decimal("500.00")
        assert variance.variance_percentage == Decimal("4.1667")
        assert variance.within_tolerance is False
