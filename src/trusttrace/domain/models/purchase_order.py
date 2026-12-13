"""Enterprise purchase order domain model."""

from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel, ConfigDict, field_validator

from trusttrace.domain.enums import PurchaseOrderStatus
from trusttrace.domain.policies import (
    PO_ID_PATTERN,
    VENDOR_ID_PATTERN,
    validate_currency_code,
    validate_decimal_value,
    validate_identifier,
)


class PurchaseOrder(BaseModel):
    """Synthetic enterprise purchase order record (DATABASE.md §5.3)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    po_id: str
    vendor_id: str
    po_amount: Decimal
    currency_code: str
    status: PurchaseOrderStatus
    tolerance_percentage: Decimal | None = None
    description: str | None = None

    @field_validator("po_id", mode="before")
    @classmethod
    def _validate_po_id(cls, value: object) -> str:
        return validate_identifier(value, "po_id", pattern=PO_ID_PATTERN)

    @field_validator("vendor_id", mode="before")
    @classmethod
    def _validate_vendor_id(cls, value: object) -> str:
        return validate_identifier(value, "vendor_id", pattern=VENDOR_ID_PATTERN)

    @field_validator("po_amount", mode="before")
    @classmethod
    def _validate_po_amount(cls, value: object) -> Decimal:
        return validate_decimal_value(value, "po_amount")

    @field_validator("currency_code", mode="before")
    @classmethod
    def _validate_currency(cls, value: object) -> str:
        return validate_currency_code(value)

    @field_validator("tolerance_percentage", mode="before")
    @classmethod
    def _validate_tolerance(cls, value: object) -> Decimal | None:
        if value is None:
            return None
        if isinstance(value, str) and not value.strip():
            return None
        return validate_decimal_value(
            value,
            "tolerance_percentage",
            max_value=Decimal("100"),
        )

    @field_validator("description", mode="before")
    @classmethod
    def _normalize_description(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("description must be a string.")
        stripped = value.strip()
        return stripped if stripped else None
