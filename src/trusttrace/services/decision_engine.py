"""Deterministic investigation decision engine (PRD.md §7.5, ARCHITECTURE.md §6.10)."""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field

from trusttrace.domain.enums import (
    EvidenceSourceType,
    InvestigationDisposition,
    PurchaseOrderStatus,
    VendorStatus,
)
from trusttrace.domain.models.evidence import EvidenceRecord
from trusttrace.domain.models.investigation import InvestigationFinding
from trusttrace.domain.models.invoice import Invoice, InvoiceVariance
from trusttrace.domain.models.policy import PolicyEvaluationResult
from trusttrace.domain.models.purchase_order import PurchaseOrder
from trusttrace.domain.models.vendor import Vendor
from trusttrace.services.evidence_verifier import EvidenceVerificationResult


class DecisionResult(BaseModel):
    """Structured deterministic outcome produced by DecisionEngine."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    disposition: InvestigationDisposition
    is_definitive: bool
    requires_human_review: bool
    confidence: str
    summary: str
    findings: list[InvestigationFinding] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    unresolved_questions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    applicable_policy_ids: list[str] = Field(default_factory=list)
    policy_versions: list[str] = Field(default_factory=list)
    variance: InvoiceVariance | None = None


class DecisionEngine:
    """Combines verified enterprise facts, policy evaluation, and evidence checks deterministically."""

    @staticmethod
    def _evidence_ids_by_type(
        evidence_records: Sequence[EvidenceRecord],
    ) -> dict[EvidenceSourceType, list[str]]:
        grouped: dict[EvidenceSourceType, list[str]] = {st: [] for st in EvidenceSourceType}
        for rec in evidence_records:
            grouped[rec.source_type].append(rec.evidence_id)
        return grouped

    def decide(
        self,
        *,
        invoice: Invoice | None,
        purchase_order: PurchaseOrder | None,
        vendor: Vendor | None,
        policy_result: PolicyEvaluationResult,
        verification_result: EvidenceVerificationResult,
        variance: InvoiceVariance | None = None,
        evidence_records: Sequence[EvidenceRecord] = (),
        lookup_failed: bool = False,
        lookup_error_message: str | None = None,
        unresolved_questions: Sequence[str] = (),
    ) -> DecisionResult:
        """Select the primary investigation disposition using deterministic precedence rules."""
        ev_by_type = self._evidence_ids_by_type(evidence_records)
        inv_ev = ev_by_type[EvidenceSourceType.INVOICE]
        po_ev = ev_by_type[EvidenceSourceType.PURCHASE_ORDER]
        ven_ev = ev_by_type[EvidenceSourceType.VENDOR]
        pol_ev = ev_by_type[EvidenceSourceType.POLICY]

        findings: list[InvestigationFinding] = []
        recommendations: list[str] = []
        questions: list[str] = list(unresolved_questions)
        limitations: list[str] = []
        finding_idx = 1

        def add_finding(
            summary_text: str,
            ev_ids: list[str],
            *,
            is_definitive_finding: bool,
        ) -> None:
            nonlocal finding_idx
            if not ev_ids:
                return
            findings.append(
                InvestigationFinding(
                    finding_id=f"finding-{finding_idx:03d}",
                    summary=summary_text,
                    evidence_ids=list(dict.fromkeys(ev_ids)),
                    is_definitive=is_definitive_finding,
                )
            )
            finding_idx += 1

        verified_count = len(verification_result.verified_evidence_ids)
        total_items = len(verification_result.item_results)
        confidence_label = (
            f"{verified_count} of {max(total_items, 4)} evidence checks verified"
            if total_items > 0
            else "0 evidence items verified"
        )

        # Build factual findings strictly backed by supplied evidence IDs.
        facts_verified = verification_result.all_verified and not verification_result.has_conflicts
        if invoice is not None and inv_ev:
            add_finding(
                (
                    f"Invoice {invoice.invoice_id} status is {invoice.status.value} for "
                    f"{invoice.invoice_amount} {invoice.currency_code}, referencing PO {invoice.po_id} "
                    f"and vendor {invoice.vendor_id}."
                ),
                inv_ev,
                is_definitive_finding=facts_verified and not verification_result.has_unverified,
            )

        if purchase_order is not None and po_ev:
            tol_str = (
                f"{purchase_order.tolerance_percentage}%"
                if purchase_order.tolerance_percentage is not None
                else "not configured"
            )
            add_finding(
                (
                    f"Purchase order {purchase_order.po_id} status is {purchase_order.status.value} "
                    f"with amount {purchase_order.po_amount} {purchase_order.currency_code} "
                    f"(tolerance: {tol_str})."
                ),
                po_ev,
                is_definitive_finding=facts_verified and not verification_result.has_unverified,
            )

        if vendor is not None and ven_ev:
            add_finding(
                (
                    f"Vendor {vendor.vendor_id} ({vendor.vendor_name}) status is "
                    f"{vendor.vendor_status.value}."
                ),
                ven_ev,
                is_definitive_finding=facts_verified and not verification_result.has_unverified,
            )

        if variance is not None and inv_ev and po_ev:
            if variance.calculation_status == "SUCCESS" and variance.variance_percentage is not None:
                add_finding(
                    (
                        f"Calculated monetary variance is {variance.variance_amount} "
                        f"{variance.currency_code} ({variance.variance_percentage}%)."
                    ),
                    inv_ev + po_ev,
                    is_definitive_finding=facts_verified,
                )
            elif variance.calculation_status == "CURRENCY_MISMATCH":
                add_finding(
                    (
                        f"Currency mismatch prevents monetary comparison: invoice uses "
                        f"{invoice.currency_code if invoice else variance.currency_code} while PO "
                        f"{variance.po_id} uses {purchase_order.currency_code if purchase_order else 'unknown'}."
                    ),
                    inv_ev + po_ev,
                    is_definitive_finding=facts_verified,
                )
            elif variance.calculation_status == "ZERO_DENOMINATOR":
                add_finding(
                    (
                        f"PO {variance.po_id} amount is 0.00 {variance.currency_code}; "
                        f"variance amount is {variance.variance_amount} {variance.currency_code} "
                        "and percentage variance is undefined."
                    ),
                    inv_ev + po_ev,
                    is_definitive_finding=facts_verified,
                )

        if policy_result.applicable_policy_ids and pol_ev:
            add_finding(
                policy_result.reason,
                pol_ev + inv_ev + po_ev,
                is_definitive_finding=facts_verified and not policy_result.conflict_detected,
            )

        # 1. Lookup / execution failure must not masquerade as missing record or clean match.
        if lookup_failed:
            detail = lookup_error_message or "One or more required repository lookups failed."
            questions.append(detail)
            limitations.append(
                "Investigation could not verify all required records due to a retrieval failure."
            )
            recommendations.append("Retry the failed retrieval or escalate to system support.")
            return DecisionResult(
                disposition=InvestigationDisposition.INVESTIGATION_FAILED,
                is_definitive=False,
                requires_human_review=True,
                confidence=confidence_label,
                summary=f"Investigation failed before completing required lookups: {detail}",
                findings=findings,
                recommendations=recommendations,
                unresolved_questions=list(dict.fromkeys(questions)),
                limitations=limitations,
                applicable_policy_ids=policy_result.applicable_policy_ids,
                policy_versions=policy_result.policy_versions,
                variance=variance,
            )

        # 2. Conflicting evidence escalates to human review.
        if verification_result.has_conflicts:
            questions.extend(verification_result.conflict_details)
            limitations.append(
                "Evidence snapshots conflict with authoritative records or cross-record references."
            )
            recommendations.append("Escalate to a human reviewer to resolve conflicting records.")
            return DecisionResult(
                disposition=InvestigationDisposition.CONFLICTING_EVIDENCE,
                is_definitive=False,
                requires_human_review=True,
                confidence=confidence_label,
                summary=verification_result.summary,
                findings=findings,
                recommendations=recommendations,
                unresolved_questions=list(dict.fromkeys(questions)),
                limitations=limitations,
                applicable_policy_ids=policy_result.applicable_policy_ids,
                policy_versions=policy_result.policy_versions,
                variance=variance,
            )

        # 3. Unverified evidence cannot support a definitive verified disposition.
        if verification_result.has_unverified:
            limitations.append(
                "One or more evidence records were not verified against authoritative repositories."
            )
            questions.append("Complete repository source verification for unverified evidence items.")
            recommendations.append("Re-run evidence verification or route to human review.")
            return DecisionResult(
                disposition=InvestigationDisposition.REQUIRES_HUMAN_REVIEW,
                is_definitive=False,
                requires_human_review=True,
                confidence=confidence_label,
                summary="Evidence remains unverified; human review is required before concluding.",
                findings=findings,
                recommendations=recommendations,
                unresolved_questions=list(dict.fromkeys(questions)),
                limitations=limitations,
                applicable_policy_ids=policy_result.applicable_policy_ids,
                policy_versions=policy_result.policy_versions,
                variance=variance,
            )

        # 4. Missing mandatory records or missing verified evidence.
        if (
            invoice is None
            or purchase_order is None
            or vendor is None
            or not verification_result.all_mandatory_present
        ):
            if invoice is None:
                questions.append("Target invoice record was not retrieved or does not exist.")
            if invoice is not None and purchase_order is None:
                msg = f"Purchase order '{invoice.po_id}' referenced by invoice '{invoice.invoice_id}' was not found."
                questions.append(msg)
                if inv_ev:
                    add_finding(msg, inv_ev, is_definitive_finding=False)
            if invoice is not None and vendor is None:
                msg = f"Vendor '{invoice.vendor_id}' referenced by invoice '{invoice.invoice_id}' was not found."
                questions.append(msg)
                if inv_ev:
                    add_finding(msg, inv_ev, is_definitive_finding=False)
            for req in verification_result.missing_requirements:
                questions.append(f"Missing mandatory evidence: {req}.")

            limitations.append("Mandatory investigation evidence is missing or incomplete.")
            recommendations.append("Escalate to human review to obtain or verify missing source records.")
            return DecisionResult(
                disposition=InvestigationDisposition.MISSING_EVIDENCE,
                is_definitive=False,
                requires_human_review=True,
                confidence=confidence_label,
                summary="Mandatory source evidence is missing; cannot issue a definitive match or violation.",
                findings=findings,
                recommendations=recommendations,
                unresolved_questions=list(dict.fromkeys(questions)),
                limitations=limitations,
                applicable_policy_ids=policy_result.applicable_policy_ids,
                policy_versions=policy_result.policy_versions,
                variance=variance,
            )

        # 5. Conflicting applicable procurement policies require human review.
        if policy_result.conflict_detected:
            questions.append(policy_result.reason)
            limitations.append("Multiple active policy versions conflict; no rule was chosen arbitrarily.")
            recommendations.append("Escalate to procurement policy owner for rule clarification.")
            return DecisionResult(
                disposition=InvestigationDisposition.REQUIRES_HUMAN_REVIEW,
                is_definitive=False,
                requires_human_review=True,
                confidence=confidence_label,
                summary=policy_result.reason,
                findings=findings,
                recommendations=recommendations,
                unresolved_questions=list(dict.fromkeys(questions)),
                limitations=limitations,
                applicable_policy_ids=policy_result.applicable_policy_ids,
                policy_versions=policy_result.policy_versions,
                variance=variance,
            )

        # 6. Inactive vendor check (PRD AC-005).
        if vendor.vendor_status == VendorStatus.INACTIVE:
            recommendations.append(
                f"Hold invoice {invoice.invoice_id} and verify vendor {vendor.vendor_id} onboarding status."
            )
            return DecisionResult(
                disposition=InvestigationDisposition.VENDOR_INACTIVE,
                is_definitive=True,
                requires_human_review=True,
                confidence=confidence_label,
                summary=(
                    f"Vendor {vendor.vendor_id} ({vendor.vendor_name}) is INACTIVE; "
                    f"invoice {invoice.invoice_id} cannot be approved."
                ),
                findings=findings,
                recommendations=recommendations,
                unresolved_questions=list(dict.fromkeys(questions)),
                limitations=limitations,
                applicable_policy_ids=policy_result.applicable_policy_ids,
                policy_versions=policy_result.policy_versions,
                variance=variance,
            )

        # 7. Cancelled PO policy violation (POL-004).
        if purchase_order.status == PurchaseOrderStatus.CANCELLED:
            recommendations.append(
                f"Reject or escalate invoice {invoice.invoice_id} because PO {purchase_order.po_id} is CANCELLED."
            )
            return DecisionResult(
                disposition=InvestigationDisposition.POLICY_VIOLATION,
                is_definitive=True,
                requires_human_review=True,
                confidence=confidence_label,
                summary=(
                    f"Policy violation: invoice {invoice.invoice_id} references CANCELLED "
                    f"purchase order {purchase_order.po_id}."
                ),
                findings=findings,
                recommendations=recommendations,
                unresolved_questions=list(dict.fromkeys(questions)),
                limitations=limitations,
                applicable_policy_ids=policy_result.applicable_policy_ids,
                policy_versions=policy_result.policy_versions,
                variance=variance,
            )

        # 8. Currency mismatch, zero-amount PO, or missing policy/tolerance threshold.
        if (
            policy_result.missing_policy_data
            or (variance is not None and variance.calculation_status in {"CURRENCY_MISMATCH", "ZERO_DENOMINATOR"})
        ):
            questions.append(policy_result.reason)
            limitations.append(
                "Deterministic policy threshold check could not complete due to missing or incompatible inputs."
            )
            recommendations.append("Route to human reviewer to verify currency/tolerance terms.")
            return DecisionResult(
                disposition=InvestigationDisposition.REQUIRES_HUMAN_REVIEW,
                is_definitive=False,
                requires_human_review=True,
                confidence=confidence_label,
                summary=policy_result.reason,
                findings=findings,
                recommendations=recommendations,
                unresolved_questions=list(dict.fromkeys(questions)),
                limitations=limitations,
                applicable_policy_ids=policy_result.applicable_policy_ids,
                policy_versions=policy_result.policy_versions,
                variance=variance,
            )

        # 9. Over-tolerance discrepancy (PRD AC-003).
        if policy_result.within_tolerance is False:
            recommendations.append(
                f"Escalate invoice {invoice.invoice_id} variance for finance reviewer disposition."
            )
            return DecisionResult(
                disposition=InvestigationDisposition.DISCREPANCY_FOUND,
                is_definitive=True,
                requires_human_review=True,
                confidence=confidence_label,
                summary=policy_result.reason,
                findings=findings,
                recommendations=recommendations,
                unresolved_questions=list(dict.fromkeys(questions)),
                limitations=limitations,
                applicable_policy_ids=policy_result.applicable_policy_ids,
                policy_versions=policy_result.policy_versions,
                variance=variance,
            )

        # 10. Non-tolerance procurement policy breach.
        if policy_result.violation_detected:
            recommendations.append(
                f"Escalate invoice {invoice.invoice_id} for procurement policy violation review."
            )
            return DecisionResult(
                disposition=InvestigationDisposition.POLICY_VIOLATION,
                is_definitive=True,
                requires_human_review=True,
                confidence=confidence_label,
                summary=policy_result.reason,
                findings=findings,
                recommendations=recommendations,
                unresolved_questions=list(dict.fromkeys(questions)),
                limitations=limitations,
                applicable_policy_ids=policy_result.applicable_policy_ids,
                policy_versions=policy_result.policy_versions,
                variance=variance,
            )

        # 10. Normal match within tolerance (PRD AC-002).
        if purchase_order.status == PurchaseOrderStatus.CLOSED:
            limitations.append(
                f"Purchase order {purchase_order.po_id} is CLOSED; verify whether late invoicing is expected."
            )
        recommendations.append(
            f"No discrepancy detected for invoice {invoice.invoice_id}; eligible for standard release."
        )
        return DecisionResult(
            disposition=InvestigationDisposition.MATCHED,
            is_definitive=True,
            requires_human_review=False,
            confidence=confidence_label,
            summary=(
                f"Invoice {invoice.invoice_id} matches purchase order {purchase_order.po_id} "
                "within configured policy tolerance and vendor status is ACTIVE."
            ),
            findings=findings,
            recommendations=recommendations,
            unresolved_questions=list(dict.fromkeys(questions)),
            limitations=limitations,
            applicable_policy_ids=policy_result.applicable_policy_ids,
            policy_versions=policy_result.policy_versions,
            variance=variance,
        )
