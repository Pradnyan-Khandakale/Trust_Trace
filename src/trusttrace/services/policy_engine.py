"""Deterministic procurement policy retrieval, applicability, and evaluation service."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from datetime import date

from trusttrace.domain.enums import PolicyStatus, PurchaseOrderStatus
from trusttrace.domain.exceptions import DomainValidationError
from trusttrace.domain.models.invoice import Invoice, InvoiceVariance
from trusttrace.domain.models.policy import PolicyEvaluationResult, ProcurementPolicy
from trusttrace.domain.models.purchase_order import PurchaseOrder
from trusttrace.domain.policies import (
    calculate_monetary_variance,
    is_variance_within_tolerance,
)
from trusttrace.infrastructure.database.repositories.policy_repository import PolicyRepository
from trusttrace.utils.datetime_utils import utc_now


class PolicyEngine:
    """Evaluates enterprise invoice and PO facts against persisted procurement policies."""

    def __init__(
        self,
        policy_repository: PolicyRepository,
        *,
        clock: Callable[[], date] | None = None,
    ) -> None:
        self._policy_repository = policy_repository
        self._clock = clock or (lambda: utc_now().date())

    def get_applicable_policies(
        self,
        *,
        topic: str | None = None,
        as_of_date: date | None = None,
    ) -> tuple[list[ProcurementPolicy], list[str]]:
        """Retrieve active policies effective on or before as_of_date and detect conflicts.

        Conflict rule (DATABASE.md §5.4):
        If multiple ACTIVE versions of the same logical `policy_id` are simultaneously
        effective on `as_of_date`, both are returned and flagged as conflicting rather
        than silently picking one version.
        """
        effective_date = as_of_date or self._clock()
        candidates = self._policy_repository.search_policies(
            topic=topic,
            status=PolicyStatus.ACTIVE,
            as_of_date=effective_date,
        )

        by_policy_id: dict[str, list[ProcurementPolicy]] = defaultdict(list)
        for policy in candidates:
            by_policy_id[policy.policy_id].append(policy)

        conflicting_ids = sorted(
            policy_id for policy_id, versions in by_policy_id.items() if len(versions) > 1
        )
        return candidates, conflicting_ids

    @staticmethod
    def calculate_variance(
        invoice: Invoice,
        purchase_order: PurchaseOrder | None,
    ) -> InvoiceVariance | None:
        """Compute deterministic Decimal variance between an invoice and purchase order."""
        if purchase_order is None:
            return None

        if invoice.currency_code != purchase_order.currency_code:
            return InvoiceVariance(
                invoice_id=invoice.invoice_id,
                po_id=purchase_order.po_id,
                invoice_amount=invoice.invoice_amount,
                po_amount=purchase_order.po_amount,
                variance_amount=invoice.invoice_amount,
                variance_percentage=None,
                currency_code=invoice.currency_code,
                calculation_status="CURRENCY_MISMATCH",
                within_tolerance=None,
            )

        variance_amount, variance_percentage = calculate_monetary_variance(
            invoice.invoice_amount,
            invoice.currency_code,
            purchase_order.po_amount,
            purchase_order.currency_code,
        )
        if variance_percentage is None:
            return InvoiceVariance(
                invoice_id=invoice.invoice_id,
                po_id=purchase_order.po_id,
                invoice_amount=invoice.invoice_amount,
                po_amount=purchase_order.po_amount,
                variance_amount=variance_amount,
                variance_percentage=None,
                currency_code=invoice.currency_code,
                calculation_status="ZERO_DENOMINATOR",
                within_tolerance=None,
            )

        within_tolerance: bool | None = None
        if purchase_order.tolerance_percentage is not None:
            within_tolerance = is_variance_within_tolerance(
                variance_percentage,
                purchase_order.tolerance_percentage,
            )

        return InvoiceVariance(
            invoice_id=invoice.invoice_id,
            po_id=purchase_order.po_id,
            invoice_amount=invoice.invoice_amount,
            po_amount=purchase_order.po_amount,
            variance_amount=variance_amount,
            variance_percentage=variance_percentage,
            currency_code=invoice.currency_code,
            calculation_status="SUCCESS",
            within_tolerance=within_tolerance,
        )

    def evaluate(
        self,
        invoice: Invoice,
        purchase_order: PurchaseOrder | None,
        *,
        variance: InvoiceVariance | None = None,
        topic: str | None = None,
        as_of_date: date | None = None,
    ) -> PolicyEvaluationResult:
        """Evaluate invoice and purchase order against active procurement policies."""
        if invoice is None:  # pragma: no cover - defensive guard for runtime callers
            raise DomainValidationError("Invoice is required for policy evaluation.")

        effective_date = as_of_date or self._clock()
        applicable_policies, conflicting_policy_ids = self.get_applicable_policies(
            topic=topic,
            as_of_date=effective_date,
        )

        policy_ids = [p.policy_id for p in applicable_policies]
        policy_versions = [p.policy_version for p in applicable_policies]

        if not applicable_policies:
            return PolicyEvaluationResult(
                applicable_policy_ids=[],
                policy_versions=[],
                tolerance_percentage=purchase_order.tolerance_percentage if purchase_order else None,
                variance_percentage=variance.variance_percentage if variance else None,
                within_tolerance=None,
                violation_detected=False,
                conflict_detected=False,
                missing_policy_data=True,
                reason=f"No active applicable procurement policies found as of {effective_date.isoformat()}.",
            )

        if conflicting_policy_ids:
            conflict_desc = ", ".join(conflicting_policy_ids)
            return PolicyEvaluationResult(
                applicable_policy_ids=policy_ids,
                policy_versions=policy_versions,
                tolerance_percentage=purchase_order.tolerance_percentage if purchase_order else None,
                variance_percentage=variance.variance_percentage if variance else None,
                within_tolerance=None,
                violation_detected=False,
                conflict_detected=True,
                missing_policy_data=False,
                reason=(
                    f"Conflicting active policy versions detected for {conflict_desc} "
                    f"as of {effective_date.isoformat()}; manual policy review required."
                ),
            )

        if purchase_order is None:
            return PolicyEvaluationResult(
                applicable_policy_ids=policy_ids,
                policy_versions=policy_versions,
                tolerance_percentage=None,
                variance_percentage=None,
                within_tolerance=None,
                violation_detected=False,
                conflict_detected=False,
                missing_policy_data=True,
                reason=(
                    f"Purchase order '{invoice.po_id}' is missing; tolerance policy cannot be evaluated."
                ),
            )

        computed_variance = variance or self.calculate_variance(invoice, purchase_order)

        if purchase_order.status == PurchaseOrderStatus.CANCELLED:
            return PolicyEvaluationResult(
                applicable_policy_ids=policy_ids,
                policy_versions=policy_versions,
                tolerance_percentage=purchase_order.tolerance_percentage,
                variance_percentage=computed_variance.variance_percentage if computed_variance else None,
                within_tolerance=computed_variance.within_tolerance if computed_variance else None,
                violation_detected=True,
                conflict_detected=False,
                missing_policy_data=False,
                reason=(
                    f"Invoice '{invoice.invoice_id}' references CANCELLED purchase order "
                    f"'{purchase_order.po_id}'."
                ),
            )

        if computed_variance is not None and computed_variance.calculation_status == "CURRENCY_MISMATCH":
            return PolicyEvaluationResult(
                applicable_policy_ids=policy_ids,
                policy_versions=policy_versions,
                tolerance_percentage=purchase_order.tolerance_percentage,
                variance_percentage=None,
                within_tolerance=None,
                violation_detected=False,
                conflict_detected=False,
                missing_policy_data=True,
                reason=(
                    f"Currency mismatch: invoice is {invoice.currency_code} while purchase order "
                    f"'{purchase_order.po_id}' is {purchase_order.currency_code}."
                ),
            )

        if computed_variance is not None and computed_variance.calculation_status == "ZERO_DENOMINATOR":
            return PolicyEvaluationResult(
                applicable_policy_ids=policy_ids,
                policy_versions=policy_versions,
                tolerance_percentage=purchase_order.tolerance_percentage,
                variance_percentage=None,
                within_tolerance=None,
                violation_detected=False,
                conflict_detected=False,
                missing_policy_data=True,
                reason=(
                    f"Purchase order '{purchase_order.po_id}' has po_amount 0.00; percentage "
                    "variance cannot be computed against tolerance."
                ),
            )

        # DATABASE.md §5.3: structured tolerance comes from PO; never assume a default threshold.
        if purchase_order.tolerance_percentage is None:
            return PolicyEvaluationResult(
                applicable_policy_ids=policy_ids,
                policy_versions=policy_versions,
                tolerance_percentage=None,
                variance_percentage=computed_variance.variance_percentage if computed_variance else None,
                within_tolerance=None,
                violation_detected=False,
                conflict_detected=False,
                missing_policy_data=True,
                reason=(
                    f"Purchase order '{purchase_order.po_id}' has no configured tolerance_percentage; "
                    "cannot evaluate discrepancy threshold."
                ),
            )

        assert computed_variance is not None
        assert computed_variance.variance_percentage is not None
        within_tol = is_variance_within_tolerance(
            computed_variance.variance_percentage,
            purchase_order.tolerance_percentage,
        )
        policy_ref = ", ".join(
            f"{pid} v{pver}" for pid, pver in zip(policy_ids, policy_versions, strict=True)
        )
        if not within_tol:
            return PolicyEvaluationResult(
                applicable_policy_ids=policy_ids,
                policy_versions=policy_versions,
                tolerance_percentage=purchase_order.tolerance_percentage,
                variance_percentage=computed_variance.variance_percentage,
                within_tolerance=False,
                violation_detected=True,
                conflict_detected=False,
                missing_policy_data=False,
                reason=(
                    f"Observed variance {computed_variance.variance_percentage}% exceeds configured "
                    f"PO tolerance {purchase_order.tolerance_percentage}% (policies: {policy_ref})."
                ),
            )

        return PolicyEvaluationResult(
            applicable_policy_ids=policy_ids,
            policy_versions=policy_versions,
            tolerance_percentage=purchase_order.tolerance_percentage,
            variance_percentage=computed_variance.variance_percentage,
            within_tolerance=True,
            violation_detected=False,
            conflict_detected=False,
            missing_policy_data=False,
            reason=(
                f"Observed variance {computed_variance.variance_percentage}% is within configured "
                f"PO tolerance {purchase_order.tolerance_percentage}% (policies: {policy_ref})."
            ),
        )
