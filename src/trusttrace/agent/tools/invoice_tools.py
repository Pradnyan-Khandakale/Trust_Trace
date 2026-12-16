"""Read-only invoice retrieval and deterministic variance calculation tools (API.md §7.1, §7.5)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, field_validator

from trusttrace.domain.enums import (
    ErrorCode,
    EvidenceSourceType,
    EvidenceVerificationStatus,
    ToolName,
)
from trusttrace.domain.models.evidence import EvidenceRecord, ToolOutput
from trusttrace.domain.policies import INVOICE_ID_PATTERN, validate_identifier
from trusttrace.infrastructure.database.repositories.invoice_repository import InvoiceRepository
from trusttrace.infrastructure.database.repositories.purchase_order_repository import (
    PurchaseOrderRepository,
)
from trusttrace.services.policy_engine import PolicyEngine
from trusttrace.utils.identifiers import generate_uuid


class FetchInvoiceArgs(BaseModel):
    """Validated input schema for fetch_invoice."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    invoice_id: str

    @field_validator("invoice_id", mode="before")
    @classmethod
    def _validate_invoice_id(cls, value: object) -> str:
        return validate_identifier(value, "invoice_id", pattern=INVOICE_ID_PATTERN)


class CalculateInvoiceVarianceArgs(BaseModel):
    """Validated input schema for calculate_invoice_variance."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    invoice_id: str

    @field_validator("invoice_id", mode="before")
    @classmethod
    def _validate_invoice_id(cls, value: object) -> str:
        return validate_identifier(value, "invoice_id", pattern=INVOICE_ID_PATTERN)


def fetch_invoice(
    args: FetchInvoiceArgs,
    *,
    invoice_repo: InvoiceRepository,
    run_id: str,
    related_step: str,
    retrieved_at: datetime,
) -> tuple[ToolOutput, list[EvidenceRecord]]:
    """Retrieve an invoice record by ID without modifying enterprise data."""
    invoice = invoice_repo.get_by_id(args.invoice_id)
    if invoice is None:
        return (
            ToolOutput(
                tool_name=ToolName.FETCH_INVOICE,
                success=False,
                record_found=False,
                summary={"invoice_id": args.invoice_id},
                error_code=ErrorCode.RECORD_NOT_FOUND,
                error_message=f"Invoice '{args.invoice_id}' was not found.",
            ),
            [],
        )

    snapshot = {
        "invoice_id": invoice.invoice_id,
        "vendor_id": invoice.vendor_id,
        "po_id": invoice.po_id,
        "invoice_date": invoice.invoice_date.isoformat(),
        "due_date": invoice.due_date.isoformat() if invoice.due_date is not None else None,
        "invoice_amount": str(invoice.invoice_amount),
        "currency_code": invoice.currency_code,
        "status": invoice.status.value,
        "description": invoice.description,
    }
    evidence = EvidenceRecord(
        evidence_id=generate_uuid(),
        run_id=run_id,
        source_type=EvidenceSourceType.INVOICE,
        source_id=invoice.invoice_id,
        content_snapshot=snapshot,
        related_step=related_step,
        tool_name=ToolName.FETCH_INVOICE,
        verification_status=EvidenceVerificationStatus.UNVERIFIED,
        retrieved_at=retrieved_at,
    )
    return (
        ToolOutput(
            tool_name=ToolName.FETCH_INVOICE,
            success=True,
            record_found=True,
            summary=snapshot,
        ),
        [evidence],
    )


def calculate_invoice_variance(
    args: CalculateInvoiceVarianceArgs,
    *,
    invoice_repo: InvoiceRepository,
    po_repo: PurchaseOrderRepository,
    run_id: str,
    related_step: str,
    retrieved_at: datetime,
) -> tuple[ToolOutput, list[EvidenceRecord]]:
    """Deterministically calculate invoice-vs-PO monetary variance using Python Decimal."""
    del run_id, related_step, retrieved_at  # Unused; variance tool derives from persisted records.
    invoice = invoice_repo.get_by_id(args.invoice_id)
    if invoice is None:
        return (
            ToolOutput(
                tool_name=ToolName.CALCULATE_INVOICE_VARIANCE,
                success=False,
                record_found=False,
                summary={"invoice_id": args.invoice_id},
                error_code=ErrorCode.RECORD_NOT_FOUND,
                error_message=f"Invoice '{args.invoice_id}' was not found for variance calculation.",
            ),
            [],
        )

    po = po_repo.get_by_id(invoice.po_id)
    if po is None:
        return (
            ToolOutput(
                tool_name=ToolName.CALCULATE_INVOICE_VARIANCE,
                success=False,
                record_found=False,
                summary={"invoice_id": invoice.invoice_id, "po_id": invoice.po_id},
                error_code=ErrorCode.RECORD_NOT_FOUND,
                error_message=(
                    f"Referenced purchase order '{invoice.po_id}' does not exist; "
                    "variance cannot be calculated."
                ),
            ),
            [],
        )

    variance = PolicyEngine.calculate_variance(invoice, po)
    assert variance is not None
    summary: dict[str, str | int | bool | None] = {
        "invoice_id": variance.invoice_id,
        "po_id": variance.po_id,
        "invoice_amount": str(variance.invoice_amount),
        "po_amount": str(variance.po_amount),
        "variance_amount": str(variance.variance_amount),
        "variance_percentage": (
            str(variance.variance_percentage) if variance.variance_percentage is not None else None
        ),
        "currency_code": variance.currency_code,
        "calculation_status": variance.calculation_status,
        "within_tolerance": variance.within_tolerance,
        "tolerance_percentage": (
            str(po.tolerance_percentage) if isinstance(po.tolerance_percentage, Decimal) else None
        ),
    }
    return (
        ToolOutput(
            tool_name=ToolName.CALCULATE_INVOICE_VARIANCE,
            success=True,
            record_found=True,
            summary=summary,
        ),
        [],
    )
