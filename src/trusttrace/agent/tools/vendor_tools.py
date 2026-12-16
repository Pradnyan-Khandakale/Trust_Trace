"""Read-only vendor retrieval tool (API.md §7.3)."""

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
from trusttrace.domain.policies import VENDOR_ID_PATTERN, validate_identifier
from trusttrace.infrastructure.database.repositories.vendor_repository import VendorRepository
from trusttrace.utils.identifiers import generate_uuid


class FetchVendorArgs(BaseModel):
    """Validated input schema for fetch_vendor."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    vendor_id: str

    @field_validator("vendor_id", mode="before")
    @classmethod
    def _validate_vendor_id(cls, value: object) -> str:
        return validate_identifier(value, "vendor_id", pattern=VENDOR_ID_PATTERN)


def fetch_vendor(
    args: FetchVendorArgs,
    *,
    vendor_repo: VendorRepository,
    run_id: str,
    related_step: str,
    retrieved_at: datetime,
) -> tuple[ToolOutput, list[EvidenceRecord]]:
    """Retrieve vendor metadata and active/inactive status by vendor_id."""
    vendor = vendor_repo.get_by_id(args.vendor_id)
    if vendor is None:
        return (
            ToolOutput(
                tool_name=ToolName.FETCH_VENDOR,
                success=False,
                record_found=False,
                summary={"vendor_id": args.vendor_id},
                error_code=ErrorCode.RECORD_NOT_FOUND,
                error_message=f"Vendor '{args.vendor_id}' was not found.",
            ),
            [],
        )

    snapshot = {
        "vendor_id": vendor.vendor_id,
        "vendor_name": vendor.vendor_name,
        "vendor_status": vendor.vendor_status.value,
        "risk_status": vendor.risk_status.value if vendor.risk_status is not None else None,
        "registered_date": (
            vendor.registered_date.isoformat() if vendor.registered_date is not None else None
        ),
    }
    evidence = EvidenceRecord(
        evidence_id=generate_uuid(),
        run_id=run_id,
        source_type=EvidenceSourceType.VENDOR,
        source_id=vendor.vendor_id,
        content_snapshot=snapshot,
        related_step=related_step,
        tool_name=ToolName.FETCH_VENDOR,
        verification_status=EvidenceVerificationStatus.UNVERIFIED,
        retrieved_at=retrieved_at,
    )
    return (
        ToolOutput(
            tool_name=ToolName.FETCH_VENDOR,
            success=True,
            record_found=True,
            summary=snapshot,
        ),
        [evidence],
    )
