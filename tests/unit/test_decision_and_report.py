"""Unit tests for DecisionEngine, ReportGenerator, and service boundary isolation."""

from __future__ import annotations

import ast
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from trusttrace.domain.enums import (
    ActionExecutionStatus,
    ActionType,
    ApplicationRole,
    ApprovalStatus,
    EvidenceSourceType,
    EvidenceVerificationStatus,
    InvestigationDisposition,
    InvoiceStatus,
    PurchaseOrderStatus,
    VendorRiskStatus,
    VendorStatus,
)
from trusttrace.domain.exceptions import EvidenceValidationError
from trusttrace.domain.models import (
    ApprovalRequest,
    ApprovedActionPayload,
    CaseNote,
    EvidenceRecord,
    Invoice,
    InvoiceVariance,
    PolicyEvaluationResult,
    PurchaseOrder,
    Vendor,
)
from trusttrace.domain.policies import compute_action_payload_hash
from trusttrace.services.decision_engine import DecisionEngine
from trusttrace.services.evidence_verifier import EvidenceItemVerification, EvidenceVerificationResult
from trusttrace.services.report_generator import ReportGenerator

UTC_NOW = datetime(2026, 12, 14, 12, 0, 0, tzinfo=timezone.utc)


def _ev(eid: str, stype: EvidenceSourceType, sid: str) -> EvidenceRecord:
    return EvidenceRecord(
        evidence_id=eid,
        run_id="run-1",
        source_type=stype,
        source_id=sid,
        content_snapshot={"id": sid},
        related_step="step-1",
        retrieved_at=UTC_NOW,
    )


def _verified_result(records: list[EvidenceRecord]) -> EvidenceVerificationResult:
    return EvidenceVerificationResult(
        run_id="run-1",
        all_mandatory_present=True,
        all_verified=True,
        has_conflicts=False,
        has_unverified=False,
        item_results=[
            EvidenceItemVerification(
                evidence_id=r.evidence_id,
                source_type=r.source_type,
                source_id=r.source_id,
                status=EvidenceVerificationStatus.VERIFIED,
                source_exists=True,
                snapshot_matches_source=True,
                explanation="Verified.",
            )
            for r in records
        ],
        verified_evidence_ids=[r.evidence_id for r in records],
        summary="All verified.",
    )


def _base_entities(
    *,
    inv_amt: str = "10000.00",
    inv_curr: str = "INR",
    po_amt: str = "10000.00",
    po_curr: str = "INR",
    po_status: PurchaseOrderStatus = PurchaseOrderStatus.OPEN,
    tolerance: str | None = "2.00",
    vendor_status: VendorStatus = VendorStatus.ACTIVE,
) -> tuple[Invoice, PurchaseOrder, Vendor]:
    inv = Invoice(
        invoice_id="INV-1001",
        vendor_id="VEN-001",
        po_id="PO-2001",
        invoice_date=date(2026, 11, 1),
        invoice_amount=Decimal(inv_amt),
        currency_code=inv_curr,
        status=InvoiceStatus.PENDING,
    )
    po = PurchaseOrder(
        po_id="PO-2001",
        vendor_id="VEN-001",
        po_amount=Decimal(po_amt),
        currency_code=po_curr,
        status=po_status,
        tolerance_percentage=Decimal(tolerance) if tolerance is not None else None,
    )
    ven = Vendor(
        vendor_id="VEN-001",
        vendor_name="Northwind Logistics Pvt Ltd",
        vendor_status=vendor_status,
        risk_status=VendorRiskStatus.LOW,
    )
    return inv, po, ven


def _base_evidence() -> list[EvidenceRecord]:
    return [
        _ev("ev-inv", EvidenceSourceType.INVOICE, "INV-1001"),
        _ev("ev-po", EvidenceSourceType.PURCHASE_ORDER, "PO-2001"),
        _ev("ev-ven", EvidenceSourceType.VENDOR, "VEN-001"),
        _ev("ev-pol", EvidenceSourceType.POLICY, "POL-REC-001"),
    ]


def test_decision_engine_all_core_dispositions() -> None:
    """DecisionEngine deterministically classifies every documented disposition."""
    engine = DecisionEngine()
    records = _base_evidence()
    verified = _verified_result(records)

    # 1. MATCHED
    inv, po, ven = _base_entities(inv_amt="10100.00", po_amt="10000.00", tolerance="2.00")
    pol_ok = PolicyEvaluationResult(
        applicable_policy_ids=["POL-001"],
        policy_versions=["1.0"],
        tolerance_percentage=Decimal("2.00"),
        variance_percentage=Decimal("1.0000"),
        within_tolerance=True,
        reason="Within tolerance.",
    )
    var_ok = InvoiceVariance(
        invoice_id="INV-1001",
        po_id="PO-2001",
        invoice_amount=Decimal("10100.00"),
        po_amount=Decimal("10000.00"),
        variance_amount=Decimal("100.00"),
        variance_percentage=Decimal("1.0000"),
        currency_code="INR",
        within_tolerance=True,
    )
    res_match = engine.decide(
        invoice=inv,
        purchase_order=po,
        vendor=ven,
        policy_result=pol_ok,
        verification_result=verified,
        variance=var_ok,
        evidence_records=records,
    )
    assert res_match.disposition is InvestigationDisposition.MATCHED
    assert res_match.is_definitive is True
    assert res_match.requires_human_review is False

    # 2. DISCREPANCY_FOUND
    pol_over = PolicyEvaluationResult(
        applicable_policy_ids=["POL-001"],
        policy_versions=["1.0"],
        tolerance_percentage=Decimal("2.00"),
        variance_percentage=Decimal("4.1667"),
        within_tolerance=False,
        violation_detected=True,
        reason="Variance exceeds tolerance.",
    )
    res_disc = engine.decide(
        invoice=inv,
        purchase_order=po,
        vendor=ven,
        policy_result=pol_over,
        verification_result=verified,
        variance=var_ok,
        evidence_records=records,
    )
    assert res_disc.disposition is InvestigationDisposition.DISCREPANCY_FOUND
    assert res_disc.is_definitive is True

    # 3. VENDOR_INACTIVE (even when discrepancy also present, vendor status takes priority)
    _, _, inactive_ven = _base_entities(vendor_status=VendorStatus.INACTIVE)
    res_ven = engine.decide(
        invoice=inv,
        purchase_order=po,
        vendor=inactive_ven,
        policy_result=pol_over,
        verification_result=verified,
        variance=var_ok,
        evidence_records=records,
    )
    assert res_ven.disposition is InvestigationDisposition.VENDOR_INACTIVE
    assert any("exceeds tolerance" in f.summary for f in res_ven.findings)

    # 4. POLICY_VIOLATION (CANCELLED PO)
    _, cancelled_po, _ = _base_entities(po_status=PurchaseOrderStatus.CANCELLED)
    res_cancel = engine.decide(
        invoice=inv,
        purchase_order=cancelled_po,
        vendor=ven,
        policy_result=pol_over,
        verification_result=verified,
        evidence_records=records,
    )
    assert res_cancel.disposition is InvestigationDisposition.POLICY_VIOLATION

    # 4b. Non-tolerance PolicyEvaluationResult.violation_detected maps to POLICY_VIOLATION, not DISCREPANCY_FOUND
    pol_breach_only = PolicyEvaluationResult(
        applicable_policy_ids=["POL-004"],
        policy_versions=["1.0"],
        tolerance_percentage=Decimal("2.00"),
        variance_percentage=Decimal("0.0000"),
        within_tolerance=True,
        violation_detected=True,
        reason="Procurement policy violation detected despite within-tolerance amount.",
    )
    res_breach = engine.decide(
        invoice=inv,
        purchase_order=po,
        vendor=ven,
        policy_result=pol_breach_only,
        verification_result=verified,
        variance=var_ok,
        evidence_records=records,
    )
    assert res_breach.disposition is InvestigationDisposition.POLICY_VIOLATION

    # 5. MISSING_EVIDENCE (missing PO overrides inactive vendor for definitive claims)
    partial_ver = verified.model_copy(
        update={
            "all_mandatory_present": False,
            "all_verified": False,
            "missing_requirements": ["PURCHASE_ORDER: not retrieved"],
        }
    )
    res_missing = engine.decide(
        invoice=inv,
        purchase_order=None,
        vendor=inactive_ven,
        policy_result=PolicyEvaluationResult(missing_policy_data=True, reason="PO missing."),
        verification_result=partial_ver,
        evidence_records=[records[0], records[2], records[3]],
    )
    assert res_missing.disposition is InvestigationDisposition.MISSING_EVIDENCE
    assert res_missing.is_definitive is False

    # 6. CONFLICTING_EVIDENCE
    conflict_ver = verified.model_copy(
        update={
            "all_verified": False,
            "has_conflicts": True,
            "conflict_details": ["Invoice snapshot amount mismatches DB."],
        }
    )
    res_conflict = engine.decide(
        invoice=inv,
        purchase_order=po,
        vendor=ven,
        policy_result=pol_ok,
        verification_result=conflict_ver,
        evidence_records=records,
    )
    assert res_conflict.disposition is InvestigationDisposition.CONFLICTING_EVIDENCE
    assert res_conflict.is_definitive is False

    # 7. Unverified evidence -> REQUIRES_HUMAN_REVIEW
    unver = verified.model_copy(
        update={
            "all_verified": False,
            "has_unverified": True,
            "unverified_evidence_ids": ["ev-inv"],
        }
    )
    res_unver = engine.decide(
        invoice=inv,
        purchase_order=po,
        vendor=ven,
        policy_result=pol_ok,
        verification_result=unver,
        evidence_records=records,
    )
    assert res_unver.disposition is InvestigationDisposition.REQUIRES_HUMAN_REVIEW

    # 8. Policy conflict -> REQUIRES_HUMAN_REVIEW
    res_pol_conflict = engine.decide(
        invoice=inv,
        purchase_order=po,
        vendor=ven,
        policy_result=PolicyEvaluationResult(
            applicable_policy_ids=["POL-001", "POL-001"],
            policy_versions=["1.0", "1.1"],
            conflict_detected=True,
            reason="Conflicting active POL-001 versions.",
        ),
        verification_result=verified,
        evidence_records=records,
    )
    assert res_pol_conflict.disposition is InvestigationDisposition.REQUIRES_HUMAN_REVIEW

    # 9. Lookup failure -> INVESTIGATION_FAILED (not MISSING_EVIDENCE)
    res_failed = engine.decide(
        invoice=inv,
        purchase_order=None,
        vendor=None,
        policy_result=PolicyEvaluationResult(missing_policy_data=True, reason="Lookup error."),
        verification_result=partial_ver,
        evidence_records=[records[0]],
        lookup_failed=True,
        lookup_error_message="SQLite connection timeout during PO lookup.",
    )
    assert res_failed.disposition is InvestigationDisposition.INVESTIGATION_FAILED


def test_report_generator_determinism_citations_and_approval_honesty() -> None:
    """ReportGenerator is deterministic, enforces citations, and never implies unexecuted writes."""
    records = _base_evidence()
    verified = _verified_result(records)
    inv, po, ven = _base_entities()
    decision = DecisionEngine().decide(
        invoice=inv,
        purchase_order=po,
        vendor=ven,
        policy_result=PolicyEvaluationResult(
            applicable_policy_ids=["POL-001"],
            policy_versions=["1.0"],
            tolerance_percentage=Decimal("2.00"),
            variance_percentage=Decimal("0.0000"),
            within_tolerance=True,
            reason="Matched within tolerance.",
        ),
        verification_result=verified,
        evidence_records=records,
    )

    generator = ReportGenerator(clock=lambda: UTC_NOW)
    report_a = generator.generate(
        run_id="run-1",
        case_id="case-1",
        invoice_id="INV-1001",
        decision=decision,
        verification=verified,
        evidence_records=records,
    )
    report_b = generator.generate(
        run_id="run-1",
        case_id="case-1",
        invoice_id="INV-1001",
        decision=decision,
        verification=verified,
        evidence_records=records,
    )
    assert report_a == report_b
    assert generator.render_json(report_a) == generator.render_json(report_b)
    assert generator.render_markdown(report_a) == generator.render_markdown(report_b)

    # Reject dangling/invented evidence citations
    with pytest.raises(EvidenceValidationError, match="unsupplied evidence IDs"):
        generator.generate(
            run_id="run-1",
            case_id="case-1",
            invoice_id="INV-1001",
            decision=decision,
            verification=verified,
            evidence_records=records[1:],  # missing ev-inv cited in findings
        )

    # Pending approval never implies case note creation
    payload = ApprovedActionPayload(
        case_id="case-1",
        run_id="run-1",
        invoice_id="INV-1001",
        disposition=InvestigationDisposition.MATCHED,
        note_content="Matched cleanly.",
    )
    pending_app = ApprovalRequest(
        approval_id="app-1",
        run_id="run-1",
        case_id="case-1",
        action_payload=payload,
        action_hash=compute_action_payload_hash(ActionType.CREATE_CASE_NOTE, payload),
        idempotency_key="idem-1",
        created_at=UTC_NOW,
    )
    pending_report = generator.generate(
        run_id="run-1",
        case_id="case-1",
        invoice_id="INV-1001",
        decision=decision,
        verification=verified,
        evidence_records=records,
        approval=pending_app,
    )
    assert any("PENDING; no write operation has executed" in lim for lim in pending_report.limitations)

    # Executed approval + CaseNote explicitly documented
    executed_app = ApprovalRequest(
        approval_id="app-1",
        run_id="run-1",
        case_id="case-1",
        action_payload=payload,
        action_hash=compute_action_payload_hash(ActionType.CREATE_CASE_NOTE, payload),
        idempotency_key="idem-1",
        approval_status=ApprovalStatus.APPROVED,
        execution_status=ActionExecutionStatus.SUCCEEDED,
        reviewer_id="demo:reviewer",
        reviewer_role=ApplicationRole.REVIEWER,
        decided_at=UTC_NOW,
        executed_at=UTC_NOW,
        created_at=UTC_NOW,
    )
    note = CaseNote(
        note_id="note-1",
        case_id="case-1",
        run_id="run-1",
        approval_id="app-1",
        note_content="Matched cleanly.",
        created_at=UTC_NOW,
    )
    exec_report = generator.generate(
        run_id="run-1",
        case_id="case-1",
        invoice_id="INV-1001",
        decision=decision,
        verification=verified,
        evidence_records=records,
        approval=executed_app,
        case_note=note,
    )
    assert any("note-1 executed under approval app-1" in lim for lim in exec_report.limitations)


def test_services_layer_has_no_forbidden_imports() -> None:
    """Business services must remain independent of Streamlit, LangGraph, Gemini, and sqlite3."""
    services_dir = Path(__file__).resolve().parents[2] / "src" / "trusttrace" / "services"
    forbidden_roots = {"streamlit", "langgraph", "google", "sqlite3"}

    for py_file in services_dir.rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".")[0] not in forbidden_roots, (
                        f"Forbidden import in {py_file}: {alias.name}"
                    )
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".")[0] not in forbidden_roots, (
                    f"Forbidden import in {py_file}: {node.module}"
                )
