"""Enterprise vendor domain model."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, field_validator

from trusttrace.domain.enums import VendorRiskStatus, VendorStatus
from trusttrace.domain.policies import (
    VENDOR_ID_PATTERN,
    validate_identifier,
    validate_iso_date,
    validate_non_empty_str,
)


class Vendor(BaseModel):
    """Synthetic enterprise vendor record (DATABASE.md §5.1)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    vendor_id: str
    vendor_name: str
    vendor_status: VendorStatus
    risk_status: VendorRiskStatus | None = None
    registered_date: date | None = None

    @field_validator("vendor_id", mode="before")
    @classmethod
    def _validate_vendor_id(cls, value: object) -> str:
        return validate_identifier(value, "vendor_id", pattern=VENDOR_ID_PATTERN)

    @field_validator("vendor_name", mode="before")
    @classmethod
    def _validate_vendor_name(cls, value: object) -> str:
        return validate_non_empty_str(value, "vendor_name", max_length=200)

    @field_validator("registered_date", mode="before")
    @classmethod
    def _validate_registered_date(cls, value: object) -> date | None:
        if value is None:
            return None
        if isinstance(value, str) and not value.strip():
            return None
        return validate_iso_date(value, "registered_date")
