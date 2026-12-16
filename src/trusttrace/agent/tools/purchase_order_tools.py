"""Read-only purchase order retrieval tool (API.md §7.2)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, field_validator

from trusttrace.domain.enums import (
    ErrorCode,
    EvidenceSourceType,
    EvidenceVerificationStatus,
    ToolName,
)
from trusttrace.domain.models.evidence import EvidenceRecord, ToolOutput
from trusttrace.domain.policies import PO_ID_PATTERN, validate_identifier
from trusttrace.infrastructure.database.repositories.purchase_order_repository import (
    PurchaseOrderRepository,
)
from trusttrace.utils.identifiers import generate_uuid


class FetchPurchaseOrderArgs(BaseModel):
    """Validated input schema for fetch_purchase_order."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    po_id: str

    @field_validator("po_id", mode="before")
    @classmethod
    def _validate_po_id(cls, value: object) -> str:
        return validate_identifier(value, "po_id", pattern=PO_ID_PATTERN)


def fetch_purchase_order(
    args: FetchPurchaseOrderArgs,
    *,
    po_repo: PurchaseOrderRepository,
    run_id: str,
    related_step: str,
    retrieved_at: datetime,
) -> tuple[ToolOutput, list[EvidenceRecord]]:
    """Retrieve a purchase order by ID and report missing POs explicitly."""
    po = po_repo.get_by_id(args.po_id)
    if po is None:
        return (
            ToolOutput(
                tool_name=ToolName.FETCH_PURCHASE_ORDER,
                success=False,
                record_found=False,
                summary={"po_id": args.po_id},
                error_code=ErrorCode.RECORD_NOT_FOUND,
                error_message=f"Purchase order '{args.po_id}' was not found.",
            ),
            [],
        )

    snapshot = {
        "po_id": po.po_id,
        "vendor_id": po.vendor_id,
        "po_amount": str(po.po_amount),
        "currency_code": po.currency_code,
        "status": po.status.value,
        "tolerance_percentage": (
            str(po.tolerance_percentage) if po.tolerance_percentage is not None else None
        ),
        "description": po.description,
    }
    evidence = EvidenceRecord(
        evidence_id=generate_uuid(),
        run_id=run_id,
        source_type=EvidenceSourceType.PURCHASE_ORDER,
        source_id=po.po_id,
        content_snapshot=snapshot,
        related_step=related_step,
        tool_name=ToolName.FETCH_PURCHASE_ORDER,
        verification_status=EvidenceVerificationStatus.UNVERIFIED,
        retrieved_at=retrieved_at,
    )
    return (
        ToolOutput(
            tool_name=ToolName.FETCH_PURCHASE_ORDER,
            success=True,
            record_found=True,
            summary=snapshot,
        ),
        [evidence],
    )
