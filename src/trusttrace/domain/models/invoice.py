"""Enterprise invoice and variance domain models."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from trusttrace.domain.enums import InvoiceStatus
from trusttrace.domain.policies import (
    INVOICE_ID_PATTERN,
    PO_ID_PATTERN,
    VENDOR_ID_PATTERN,
    validate_currency_code,
    validate_decimal_value,
    validate_identifier,
    validate_iso_date,
)


class Invoice(BaseModel):
    """Synthetic enterprise invoice record (DATABASE.md §5.2)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    invoice_id: str
    vendor_id: str
    po_id: str
    invoice_date: date
    due_date: date | None = None
    invoice_amount: Decimal
    currency_code: str
    status: InvoiceStatus
    description: str | None = None

    @field_validator("invoice_id", mode="before")
    @classmethod
    def _validate_invoice_id(cls, value: object) -> str:
        return validate_identifier(value, "invoice_id", pattern=INVOICE_ID_PATTERN)

    @field_validator("vendor_id", mode="before")
    @classmethod
    def _validate_vendor_id(cls, value: object) -> str:
        return validate_identifier(value, "vendor_id", pattern=VENDOR_ID_PATTERN)

    @field_validator("po_id", mode="before")
    @classmethod
    def _validate_po_id(cls, value: object) -> str:
        return validate_identifier(value, "po_id", pattern=PO_ID_PATTERN)

    @field_validator("invoice_date", mode="before")
    @classmethod
    def _validate_invoice_date(cls, value: object) -> date:
        return validate_iso_date(value, "invoice_date")

    @field_validator("due_date", mode="before")
    @classmethod
    def _validate_due_date(cls, value: object) -> date | None:
        if value is None:
            return None
        if isinstance(value, str) and not value.strip():
            return None
        return validate_iso_date(value, "due_date")

    @field_validator("invoice_amount", mode="before")
    @classmethod
    def _validate_invoice_amount(cls, value: object) -> Decimal:
        return validate_decimal_value(value, "invoice_amount")

    @field_validator("currency_code", mode="before")
    @classmethod
    def _validate_currency(cls, value: object) -> str:
        return validate_currency_code(value)

    @field_validator("description", mode="before")
    @classmethod
    def _normalize_description(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("description must be a string.")
        stripped = value.strip()
        return stripped if stripped else None


class InvoiceVariance(BaseModel):
    """Deterministic financial comparison between an invoice and purchase order (API.md §7.5)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    invoice_id: str
    po_id: str
    invoice_amount: Decimal
    po_amount: Decimal
    variance_amount: Decimal
    variance_percentage: Decimal | None = None
    currency_code: str
    calculation_status: str = "SUCCESS"
    within_tolerance: bool | None = None

    @field_validator("invoice_id", mode="before")
    @classmethod
    def _validate_invoice_id(cls, value: object) -> str:
        return validate_identifier(value, "invoice_id", pattern=INVOICE_ID_PATTERN)

    @field_validator("po_id", mode="before")
    @classmethod
    def _validate_po_id(cls, value: object) -> str:
        return validate_identifier(value, "po_id", pattern=PO_ID_PATTERN)

    @field_validator("invoice_amount", "po_amount", mode="before")
    @classmethod
    def _validate_non_negative_amounts(cls, value: object, info: object) -> Decimal:
        field_name = getattr(info, "field_name", "amount")
        return validate_decimal_value(value, field_name)

    @field_validator("variance_amount", mode="before")
    @classmethod
    def _validate_variance_amount(cls, value: object) -> Decimal:
        return validate_decimal_value(value, "variance_amount", allow_negative=True)

    @field_validator("variance_percentage", mode="before")
    @classmethod
    def _validate_variance_percentage(cls, value: object) -> Decimal | None:
        if value is None:
            return None
        return validate_decimal_value(value, "variance_percentage", allow_negative=True)

    @field_validator("currency_code", mode="before")
    @classmethod
    def _validate_currency(cls, value: object) -> str:
        return validate_currency_code(value)

    @model_validator(mode="after")
    def _validate_calculation_consistency(self) -> InvoiceVariance:
        if self.po_amount == Decimal("0") and self.variance_percentage is not None:
            raise ValueError("variance_percentage must be None when po_amount is zero.")
        return self
