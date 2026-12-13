"""Shared domain validators, state transition rules, permissions, and pure financial/policy helpers."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Mapping

from trusttrace.domain.enums import (
    ActionType,
    ApplicationRole,
    ApprovalStatus,
    ErrorCode,
    InvestigationStatus,
    ToolAccessType,
    ToolName,
)
from trusttrace.domain.exceptions import (
    AuthorizationError,
    DomainValidationError,
    InvalidStateTransitionError,
)

CURRENCY_CODE_PATTERN = re.compile(r"^[A-Z]{3}$")
INVOICE_ID_PATTERN = re.compile(r"^INV-[A-Za-z0-9_-]{1,40}$")
PO_ID_PATTERN = re.compile(r"^PO-[A-Za-z0-9_-]{1,40}$")
VENDOR_ID_PATTERN = re.compile(r"^VEN-[A-Za-z0-9_-]{1,40}$")
GENERIC_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
SHA256_HEX_PATTERN = re.compile(r"^[0-9a-f]{64}$")

TERMINAL_INVESTIGATION_STATUSES: frozenset[InvestigationStatus] = frozenset(
    {
        InvestigationStatus.COMPLETED,
        InvestigationStatus.FAILED,
        InvestigationStatus.NEEDS_REVIEW,
    }
)

VALID_INVESTIGATION_TRANSITIONS: dict[InvestigationStatus, frozenset[InvestigationStatus]] = {
    InvestigationStatus.CREATED: frozenset(
        {
            InvestigationStatus.PLANNING,
            InvestigationStatus.RUNNING,
            InvestigationStatus.PAUSED,
            InvestigationStatus.FAILED,
        }
    ),
    InvestigationStatus.PLANNING: frozenset(
        {
            InvestigationStatus.RUNNING,
            InvestigationStatus.PAUSED,
            InvestigationStatus.NEEDS_REVIEW,
            InvestigationStatus.FAILED,
        }
    ),
    InvestigationStatus.RUNNING: frozenset(
        {
            InvestigationStatus.PLANNING,
            InvestigationStatus.WAITING_FOR_APPROVAL,
            InvestigationStatus.PAUSED,
            InvestigationStatus.COMPLETED,
            InvestigationStatus.NEEDS_REVIEW,
            InvestigationStatus.FAILED,
        }
    ),
    InvestigationStatus.WAITING_FOR_APPROVAL: frozenset(
        {
            InvestigationStatus.RUNNING,
            InvestigationStatus.PAUSED,
            InvestigationStatus.COMPLETED,
            InvestigationStatus.NEEDS_REVIEW,
            InvestigationStatus.FAILED,
        }
    ),
    InvestigationStatus.PAUSED: frozenset(
        {
            InvestigationStatus.PLANNING,
            InvestigationStatus.RUNNING,
            InvestigationStatus.WAITING_FOR_APPROVAL,
            InvestigationStatus.NEEDS_REVIEW,
            InvestigationStatus.FAILED,
        }
    ),
    InvestigationStatus.NEEDS_REVIEW: frozenset(
        {
            InvestigationStatus.WAITING_FOR_APPROVAL,
            InvestigationStatus.COMPLETED,
            InvestigationStatus.FAILED,
        }
    ),
    InvestigationStatus.COMPLETED: frozenset(),
    InvestigationStatus.FAILED: frozenset(),
}

VALID_APPROVAL_TRANSITIONS: dict[ApprovalStatus, frozenset[ApprovalStatus]] = {
    ApprovalStatus.PENDING: frozenset({ApprovalStatus.APPROVED, ApprovalStatus.REJECTED}),
    ApprovalStatus.APPROVED: frozenset(),
    ApprovalStatus.REJECTED: frozenset(),
}

TOOL_ACCESS_REGISTRY: dict[ToolName, ToolAccessType] = {
    ToolName.FETCH_INVOICE: ToolAccessType.READ_ONLY,
    ToolName.FETCH_PURCHASE_ORDER: ToolAccessType.READ_ONLY,
    ToolName.FETCH_VENDOR: ToolAccessType.READ_ONLY,
    ToolName.SEARCH_POLICY: ToolAccessType.READ_ONLY,
    ToolName.CALCULATE_INVOICE_VARIANCE: ToolAccessType.READ_ONLY,
    ToolName.CREATE_CASE_NOTE: ToolAccessType.APPROVAL_GATED_WRITE,
}

ROLE_PERMISSIONS: dict[ApplicationRole, frozenset[str]] = {
    ApplicationRole.INVESTIGATOR: frozenset(
        {
            "view_dashboard",
            "create_investigation",
            "view_investigation",
            "resume_investigation",
            "view_evidence",
            "view_tool_traces",
            "view_evaluation_results",
        }
    ),
    ApplicationRole.REVIEWER: frozenset(
        {
            "view_dashboard",
            "create_investigation",
            "view_investigation",
            "resume_investigation",
            "view_evidence",
            "view_tool_traces",
            "approve_case_note",
            "reject_case_note",
            "run_evaluation",
            "view_evaluation_results",
        }
    ),
    ApplicationRole.ADMINISTRATOR: frozenset(
        {
            "view_dashboard",
            "create_investigation",
            "view_investigation",
            "resume_investigation",
            "view_evidence",
            "view_tool_traces",
            "approve_case_note",
            "reject_case_note",
            "run_evaluation",
            "view_evaluation_results",
            "load_synthetic_data",
            "modify_configuration",
        }
    ),
}


def validate_non_empty_str(value: object, field_name: str, *, max_length: int | None = None) -> str:
    """Validate that a value is a non-empty stripped string."""
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be a string.")
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"{field_name} cannot be empty.")
    if max_length is not None and len(stripped) > max_length:
        raise ValueError(f"{field_name} exceeds maximum length of {max_length} characters.")
    return stripped


def validate_identifier(
    value: object,
    field_name: str,
    *,
    pattern: re.Pattern[str] = GENERIC_ID_PATTERN,
) -> str:
    """Validate a business or UUID-style identifier against an expected pattern."""
    cleaned = validate_non_empty_str(value, field_name)
    if not pattern.fullmatch(cleaned):
        raise ValueError(f"{field_name} '{cleaned}' has an invalid identifier format.")
    return cleaned


def validate_currency_code(value: object) -> str:
    """Validate an ISO 4217 three-letter uppercase currency code."""
    cleaned = validate_non_empty_str(value, "currency_code")
    if not CURRENCY_CODE_PATTERN.fullmatch(cleaned):
        raise ValueError(
            f"currency_code '{cleaned}' must be a three-letter uppercase ISO code (e.g., INR, USD)."
        )
    return cleaned


def validate_decimal_value(
    value: object,
    field_name: str,
    *,
    allow_negative: bool = False,
    max_value: Decimal | None = None,
) -> Decimal:
    """Parse and validate a finite Decimal value while rejecting binary floats."""
    if isinstance(value, bool):
        raise ValueError(f"{field_name} cannot be a boolean.")
    if isinstance(value, float):
        raise ValueError(
            f"{field_name} must be provided as a Decimal or string, not binary float."
        )
    if isinstance(value, Decimal):
        dec = value
    elif isinstance(value, (int, str)):
        raw = value.strip() if isinstance(value, str) else str(value)
        if not raw:
            raise ValueError(f"{field_name} cannot be empty.")
        try:
            dec = Decimal(raw)
        except InvalidOperation as exc:
            raise ValueError(f"{field_name} '{value}' is not a valid decimal value.") from exc
    else:
        raise ValueError(f"{field_name} must be a Decimal or canonical decimal string.")

    if not dec.is_finite():
        raise ValueError(f"{field_name} must be a finite decimal number.")
    if not allow_negative and dec < Decimal("0"):
        raise ValueError(f"{field_name} cannot be negative.")
    if max_value is not None and dec > max_value:
        raise ValueError(f"{field_name} cannot exceed {max_value}.")
    return dec


def validate_iso_date(value: object, field_name: str) -> date:
    """Validate a strict ISO 8601 calendar date (YYYY-MM-DD)."""
    if isinstance(value, datetime):
        raise ValueError(f"{field_name} must be a calendar date (YYYY-MM-DD), not a datetime.")
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        stripped = value.strip()
        try:
            return date.fromisoformat(stripped)
        except ValueError as exc:
            raise ValueError(f"{field_name} '{value}' must be a valid ISO 8601 date (YYYY-MM-DD).") from exc
    raise ValueError(f"{field_name} must be a valid ISO 8601 date.")


def validate_utc_datetime(value: object, field_name: str) -> datetime:
    """Validate a timezone-aware datetime and normalize it to UTC."""
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            raise ValueError(f"{field_name} cannot be empty.")
        try:
            dt = datetime.fromisoformat(stripped)
        except ValueError as exc:
            raise ValueError(f"{field_name} '{value}' must be a valid ISO 8601 timestamp.") from exc
    else:
        raise ValueError(f"{field_name} must be a timezone-aware datetime or ISO 8601 string.")

    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(f"{field_name} must include a timezone offset or UTC 'Z'.")
    return dt.astimezone(timezone.utc)


def validate_investigation_transition(
    current: InvestigationStatus,
    target: InvestigationStatus,
) -> None:
    """Enforce allowed investigation lifecycle transitions."""
    if target not in VALID_INVESTIGATION_TRANSITIONS[current]:
        raise InvalidStateTransitionError(
            f"Invalid investigation status transition from {current.value} to {target.value}.",
            details={"current_status": current.value, "target_status": target.value},
        )


def validate_approval_transition(
    current: ApprovalStatus,
    target: ApprovalStatus,
) -> None:
    """Enforce allowed human approval status transitions."""
    if target not in VALID_APPROVAL_TRANSITIONS[current]:
        raise InvalidStateTransitionError(
            f"Invalid approval status transition from {current.value} to {target.value}.",
            error_code=ErrorCode.APPROVAL_ALREADY_DECIDED,
            details={"current_status": current.value, "target_status": target.value},
        )


def check_role_permission(role: ApplicationRole, permission: str) -> None:
    """Verify whether the given application role is authorized for a permission."""
    allowed = ROLE_PERMISSIONS.get(role, frozenset())
    if permission not in allowed:
        raise AuthorizationError(
            f"Role '{role.value}' is not authorized to perform '{permission}'.",
            details={"role": role.value, "permission": permission},
        )


def compute_action_payload_hash(
    action_type: ActionType,
    payload: Mapping[str, object] | object,
) -> str:
    """Compute a deterministic SHA-256 hash binding an approval to its exact payload."""
    if hasattr(payload, "model_dump"):
        serialized_payload = payload.model_dump(mode="json")  # type: ignore[attr-defined]
    elif isinstance(payload, Mapping):
        serialized_payload = dict(payload)
    else:
        raise DomainValidationError("Action payload must be a structured mapping or model.")

    canonical = json.dumps(
        {"action_type": action_type.value, "payload": serialized_payload},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def calculate_monetary_variance(
    invoice_amount: Decimal,
    invoice_currency: str,
    po_amount: Decimal,
    po_currency: str,
) -> tuple[Decimal, Decimal | None]:
    """Deterministically compute variance amount and percentage using Decimal arithmetic."""
    inv_curr = validate_currency_code(invoice_currency)
    po_curr = validate_currency_code(po_currency)
    if inv_curr != po_curr:
        raise DomainValidationError(
            f"Currency mismatch between invoice ({inv_curr}) and purchase order ({po_curr}).",
            details={"invoice_currency": inv_curr, "po_currency": po_curr},
        )
    inv_amt = validate_decimal_value(invoice_amount, "invoice_amount")
    po_amt = validate_decimal_value(po_amount, "po_amount")
    variance_amount = inv_amt - po_amt
    if po_amt == Decimal("0"):
        return variance_amount, None
    variance_pct = ((variance_amount / po_amt) * Decimal("100")).quantize(
        Decimal("0.0001"),
        rounding=ROUND_HALF_UP,
    )
    return variance_amount, variance_pct


def is_variance_within_tolerance(
    variance_percentage: Decimal,
    tolerance_percentage: Decimal,
) -> bool:
    """Return True when absolute variance percentage does not exceed configured tolerance."""
    var_pct = validate_decimal_value(
        variance_percentage,
        "variance_percentage",
        allow_negative=True,
    )
    tol_pct = validate_decimal_value(
        tolerance_percentage,
        "tolerance_percentage",
        max_value=Decimal("100"),
    )
    return abs(var_pct) <= tol_pct
