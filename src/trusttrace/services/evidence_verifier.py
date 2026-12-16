"""Deterministic evidence verification and source-provenance checking service."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel, ConfigDict, Field

from trusttrace.domain.enums import (
    EvidenceSourceType,
    EvidenceVerificationStatus,
)
from trusttrace.domain.exceptions import EvidenceValidationError
from trusttrace.domain.models.evidence import EvidenceRecord, JsonSafeValue
from trusttrace.domain.models.invoice import Invoice
from trusttrace.domain.models.policy import ProcurementPolicy
from trusttrace.domain.models.purchase_order import PurchaseOrder
from trusttrace.domain.models.vendor import Vendor
from trusttrace.infrastructure.database.repositories.invoice_repository import InvoiceRepository
from trusttrace.infrastructure.database.repositories.policy_repository import PolicyRepository
from trusttrace.infrastructure.database.repositories.purchase_order_repository import (
    PurchaseOrderRepository,
)
from trusttrace.infrastructure.database.repositories.vendor_repository import VendorRepository

DEFAULT_MANDATORY_SOURCE_TYPES: tuple[EvidenceSourceType, ...] = (
    EvidenceSourceType.INVOICE,
    EvidenceSourceType.PURCHASE_ORDER,
    EvidenceSourceType.VENDOR,
    EvidenceSourceType.POLICY,
)


class EvidenceItemVerification(BaseModel):
    """Verification outcome for a single EvidenceRecord."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    evidence_id: str
    source_type: EvidenceSourceType
    source_id: str
    status: EvidenceVerificationStatus
    source_exists: bool
    snapshot_matches_source: bool | None = None
    mismatched_fields: list[str] = Field(default_factory=list)
    explanation: str


class EvidenceVerificationResult(BaseModel):
    """Aggregate verification outcome for an investigation's evidence ledger."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str
    all_mandatory_present: bool
    all_verified: bool
    has_conflicts: bool
    has_unverified: bool
    missing_requirements: list[str] = Field(default_factory=list)
    conflict_details: list[str] = Field(default_factory=list)
    item_results: list[EvidenceItemVerification] = Field(default_factory=list)
    verified_evidence_ids: list[str] = Field(default_factory=list)
    unverified_evidence_ids: list[str] = Field(default_factory=list)
    conflicting_evidence_ids: list[str] = Field(default_factory=list)
    missing_evidence_ids: list[str] = Field(default_factory=list)
    summary: str


def _decimal_equal(snapshot_val: JsonSafeValue, authoritative: Decimal | None) -> bool:
    """Compare a snapshot numeric string/value against an authoritative Decimal safely."""
    if authoritative is None:
        return snapshot_val is None or snapshot_val == ""
    if snapshot_val is None or isinstance(snapshot_val, (bool, float, list, dict)):
        return False
    try:
        return Decimal(str(snapshot_val).strip()) == authoritative
    except (InvalidOperation, ValueError):
        return False


def _str_equal(snapshot_val: JsonSafeValue, authoritative: str | None) -> bool:
    """Compare a snapshot string/enum value against an authoritative string."""
    if authoritative is None:
        return snapshot_val is None or snapshot_val == ""
    if not isinstance(snapshot_val, str):
        return False
    return snapshot_val.strip() == authoritative


class EvidenceVerifier:
    """Verifies evidence completeness, provenance, immutability, and source consistency."""

    def __init__(
        self,
        *,
        invoice_repo: InvoiceRepository,
        purchase_order_repo: PurchaseOrderRepository,
        vendor_repo: VendorRepository,
        policy_repo: PolicyRepository,
    ) -> None:
        self._invoice_repo = invoice_repo
        self._purchase_order_repo = purchase_order_repo
        self._vendor_repo = vendor_repo
        self._policy_repo = policy_repo

    def _compare_invoice(self, record: EvidenceRecord, inv: Invoice) -> list[str]:
        snap = record.content_snapshot
        mismatches: list[str] = []
        if not _str_equal(snap.get("invoice_id"), inv.invoice_id):
            mismatches.append("invoice_id")
        if not _str_equal(snap.get("vendor_id"), inv.vendor_id):
            mismatches.append("vendor_id")
        if not _str_equal(snap.get("po_id"), inv.po_id):
            mismatches.append("po_id")
        if not _decimal_equal(snap.get("invoice_amount"), inv.invoice_amount):
            mismatches.append("invoice_amount")
        if not _str_equal(snap.get("currency_code"), inv.currency_code):
            mismatches.append("currency_code")
        if not _str_equal(snap.get("status"), inv.status.value):
            mismatches.append("status")
        if "invoice_date" in snap and not _str_equal(snap.get("invoice_date"), inv.invoice_date.isoformat()):
            mismatches.append("invoice_date")
        return mismatches

    def _compare_purchase_order(self, record: EvidenceRecord, po: PurchaseOrder) -> list[str]:
        snap = record.content_snapshot
        mismatches: list[str] = []
        if not _str_equal(snap.get("po_id"), po.po_id):
            mismatches.append("po_id")
        if not _str_equal(snap.get("vendor_id"), po.vendor_id):
            mismatches.append("vendor_id")
        if not _decimal_equal(snap.get("po_amount"), po.po_amount):
            mismatches.append("po_amount")
        if not _str_equal(snap.get("currency_code"), po.currency_code):
            mismatches.append("currency_code")
        if not _str_equal(snap.get("status"), po.status.value):
            mismatches.append("status")
        if "tolerance_percentage" in snap and not _decimal_equal(
            snap.get("tolerance_percentage"), po.tolerance_percentage
        ):
            mismatches.append("tolerance_percentage")
        return mismatches

    def _compare_vendor(self, record: EvidenceRecord, vendor: Vendor) -> list[str]:
        snap = record.content_snapshot
        mismatches: list[str] = []
        if not _str_equal(snap.get("vendor_id"), vendor.vendor_id):
            mismatches.append("vendor_id")
        if not _str_equal(snap.get("vendor_name"), vendor.vendor_name):
            mismatches.append("vendor_name")
        if not _str_equal(snap.get("vendor_status"), vendor.vendor_status.value):
            mismatches.append("vendor_status")
        if "risk_status" in snap and not _str_equal(
            snap.get("risk_status"),
            vendor.risk_status.value if vendor.risk_status is not None else None,
        ):
            mismatches.append("risk_status")
        return mismatches

    def _resolve_policy(self, record: EvidenceRecord) -> ProcurementPolicy | None:
        by_rec = self._policy_repo.get_by_record_id(record.source_id)
        if by_rec is not None:
            return by_rec
        snap_version = record.content_snapshot.get("policy_version")
        if isinstance(snap_version, str) and snap_version.strip():
            return self._policy_repo.get_by_id_and_version(record.source_id, snap_version.strip())
        matches = [
            p
            for p in self._policy_repo.search_policies(status=None)
            if p.policy_id == record.source_id
        ]
        if len(matches) == 1:
            return matches[0]
        return None

    def _compare_policy(self, record: EvidenceRecord, policy: ProcurementPolicy) -> list[str]:
        snap = record.content_snapshot
        mismatches: list[str] = []
        if "policy_record_id" in snap and not _str_equal(
            snap.get("policy_record_id"), policy.policy_record_id
        ):
            mismatches.append("policy_record_id")
        if not _str_equal(snap.get("policy_id"), policy.policy_id):
            mismatches.append("policy_id")
        if not _str_equal(snap.get("policy_version"), policy.policy_version):
            mismatches.append("policy_version")
        if not _str_equal(snap.get("status"), policy.status.value):
            mismatches.append("status")
        if "policy_text" in snap and not _str_equal(snap.get("policy_text"), policy.policy_text):
            mismatches.append("policy_text")
        return mismatches

    def verify(
        self,
        *,
        run_id: str,
        evidence_records: Sequence[EvidenceRecord],
        expected_invoice_id: str | None = None,
        required_source_types: Sequence[EvidenceSourceType] = DEFAULT_MANDATORY_SOURCE_TYPES,
        perform_source_checks: bool = True,
    ) -> EvidenceVerificationResult:
        """Verify evidence provenance, run isolation, completeness, and consistency."""
        if not run_id or not run_id.strip():
            raise EvidenceValidationError("run_id is required for evidence verification.")

        for record in evidence_records:
            if record.run_id != run_id:
                raise EvidenceValidationError(
                    f"Cross-investigation evidence leakage detected: evidence '{record.evidence_id}' "
                    f"belongs to run '{record.run_id}', expected '{run_id}'.",
                    details={"evidence_id": record.evidence_id, "record_run_id": record.run_id},
                )

        item_results: list[EvidenceItemVerification] = []
        verified_ids: list[str] = []
        unverified_ids: list[str] = []
        conflicting_ids: list[str] = []
        missing_ids: list[str] = []
        conflict_details: list[str] = []

        # Track retrieved authoritative records for cross-entity consistency checks.
        auth_invoices: list[Invoice] = []
        auth_pos: list[PurchaseOrder] = []
        auth_vendors: list[Vendor] = []

        # Detect duplicate snapshots for the same (source_type, source_id) within a run.
        snapshots_by_key: dict[tuple[EvidenceSourceType, str], list[EvidenceRecord]] = defaultdict(list)
        for record in evidence_records:
            snapshots_by_key[(record.source_type, record.source_id)].append(record)

        duplicate_conflict_keys: set[tuple[EvidenceSourceType, str]] = set()
        for key, recs in snapshots_by_key.items():
            if len(recs) > 1:
                first_snap = recs[0].content_snapshot
                if any(r.content_snapshot != first_snap for r in recs[1:]):
                    duplicate_conflict_keys.add(key)
                    conflict_details.append(
                        f"Multiple contradictory snapshots retrieved for {key[0].value} '{key[1]}'."
                    )

        for record in evidence_records:
            if not perform_source_checks:
                unverified_ids.append(record.evidence_id)
                item_results.append(
                    EvidenceItemVerification(
                        evidence_id=record.evidence_id,
                        source_type=record.source_type,
                        source_id=record.source_id,
                        status=EvidenceVerificationStatus.UNVERIFIED,
                        source_exists=False,
                        snapshot_matches_source=None,
                        explanation=(
                            "Authoritative repository lookup was not performed; evidence remains UNVERIFIED."
                        ),
                    )
                )
                continue

            if (record.source_type, record.source_id) in duplicate_conflict_keys:
                conflicting_ids.append(record.evidence_id)
                item_results.append(
                    EvidenceItemVerification(
                        evidence_id=record.evidence_id,
                        source_type=record.source_type,
                        source_id=record.source_id,
                        status=EvidenceVerificationStatus.CONFLICTING,
                        source_exists=True,
                        snapshot_matches_source=False,
                        explanation=(
                            f"Conflicting duplicate snapshots exist for {record.source_type.value} "
                            f"'{record.source_id}'."
                        ),
                    )
                )
                continue

            mismatches: list[str] = []
            source_exists = False

            if record.source_type == EvidenceSourceType.INVOICE:
                inv = self._invoice_repo.get_by_id(record.source_id)
                if inv is not None:
                    source_exists = True
                    auth_invoices.append(inv)
                    mismatches = self._compare_invoice(record, inv)
            elif record.source_type == EvidenceSourceType.PURCHASE_ORDER:
                po = self._purchase_order_repo.get_by_id(record.source_id)
                if po is not None:
                    source_exists = True
                    auth_pos.append(po)
                    mismatches = self._compare_purchase_order(record, po)
            elif record.source_type == EvidenceSourceType.VENDOR:
                vendor = self._vendor_repo.get_by_id(record.source_id)
                if vendor is not None:
                    source_exists = True
                    auth_vendors.append(vendor)
                    mismatches = self._compare_vendor(record, vendor)
            elif record.source_type == EvidenceSourceType.POLICY:
                policy = self._resolve_policy(record)
                if policy is not None:
                    source_exists = True
                    mismatches = self._compare_policy(record, policy)

            if not source_exists:
                missing_ids.append(record.evidence_id)
                item_results.append(
                    EvidenceItemVerification(
                        evidence_id=record.evidence_id,
                        source_type=record.source_type,
                        source_id=record.source_id,
                        status=EvidenceVerificationStatus.MISSING,
                        source_exists=False,
                        snapshot_matches_source=None,
                        explanation=(
                            f"Authoritative {record.source_type.value} record '{record.source_id}' "
                            "was not found in repository."
                        ),
                    )
                )
            elif mismatches:
                conflicting_ids.append(record.evidence_id)
                conflict_details.append(
                    f"{record.source_type.value} '{record.source_id}' snapshot mismatches authoritative "
                    f"record on: {', '.join(mismatches)}."
                )
                item_results.append(
                    EvidenceItemVerification(
                        evidence_id=record.evidence_id,
                        source_type=record.source_type,
                        source_id=record.source_id,
                        status=EvidenceVerificationStatus.CONFLICTING,
                        source_exists=True,
                        snapshot_matches_source=False,
                        mismatched_fields=mismatches,
                        explanation=(
                            f"Snapshot for {record.source_type.value} '{record.source_id}' conflicts with "
                            f"authoritative fields: {', '.join(mismatches)}."
                        ),
                    )
                )
            else:
                verified_ids.append(record.evidence_id)
                item_results.append(
                    EvidenceItemVerification(
                        evidence_id=record.evidence_id,
                        source_type=record.source_type,
                        source_id=record.source_id,
                        status=EvidenceVerificationStatus.VERIFIED,
                        source_exists=True,
                        snapshot_matches_source=True,
                        explanation=(
                            f"Verified {record.source_type.value} '{record.source_id}' against authoritative "
                            "repository record."
                        ),
                    )
                )

        # Cross-record consistency checks across verified authoritative records.
        if expected_invoice_id is not None:
            for inv in auth_invoices:
                if inv.invoice_id != expected_invoice_id:
                    conflict_details.append(
                        f"Retrieved invoice '{inv.invoice_id}' does not match requested "
                        f"invoice '{expected_invoice_id}'."
                    )

        if len({inv.invoice_id for inv in auth_invoices}) > 1:
            conflict_details.append("Multiple distinct invoices present in a single investigation ledger.")

        for inv in auth_invoices:
            for po in auth_pos:
                if po.po_id != inv.po_id:
                    conflict_details.append(
                        f"Retrieved PO '{po.po_id}' does not match invoice '{inv.invoice_id}' "
                        f"reference '{inv.po_id}'."
                    )
                if po.vendor_id != inv.vendor_id:
                    conflict_details.append(
                        f"Vendor mismatch: invoice '{inv.invoice_id}' references vendor '{inv.vendor_id}' "
                        f"while PO '{po.po_id}' belongs to vendor '{po.vendor_id}'."
                    )
            for vendor in auth_vendors:
                if vendor.vendor_id != inv.vendor_id:
                    conflict_details.append(
                        f"Retrieved vendor '{vendor.vendor_id}' does not match invoice '{inv.invoice_id}' "
                        f"vendor '{inv.vendor_id}'."
                    )

        # Check mandatory source-type completeness.
        verified_types = {
            item.source_type
            for item in item_results
            if item.status == EvidenceVerificationStatus.VERIFIED
        }
        present_types = {record.source_type for record in evidence_records}
        missing_requirements: list[str] = []
        for req_type in required_source_types:
            if perform_source_checks:
                if req_type not in verified_types:
                    if req_type not in present_types:
                        missing_requirements.append(f"{req_type.value}: not retrieved")
                    else:
                        missing_requirements.append(f"{req_type.value}: not verified")
            else:
                if req_type not in present_types:
                    missing_requirements.append(f"{req_type.value}: not retrieved")

        has_conflicts = bool(conflicting_ids) or bool(conflict_details)
        has_unverified = bool(unverified_ids)
        all_mandatory_present = len(missing_requirements) == 0 and not missing_ids
        all_verified = (
            perform_source_checks
            and len(evidence_records) > 0
            and not has_unverified
            and not has_conflicts
            and not missing_ids
            and all_mandatory_present
        )

        if has_conflicts:
            summary = f"Evidence verification detected conflicts ({len(conflict_details)} issue(s))."
        elif has_unverified:
            summary = f"{len(unverified_ids)} evidence item(s) remain UNVERIFIED."
        elif not all_mandatory_present:
            summary = f"Missing mandatory evidence: {', '.join(missing_requirements)}."
        else:
            summary = f"Verified {len(verified_ids)} evidence record(s) across all mandatory sources."

        return EvidenceVerificationResult(
            run_id=run_id,
            all_mandatory_present=all_mandatory_present,
            all_verified=all_verified,
            has_conflicts=has_conflicts,
            has_unverified=has_unverified,
            missing_requirements=missing_requirements,
            conflict_details=conflict_details,
            item_results=item_results,
            verified_evidence_ids=verified_ids,
            unverified_evidence_ids=unverified_ids,
            conflicting_evidence_ids=conflicting_ids,
            missing_evidence_ids=missing_ids,
            summary=summary,
        )
