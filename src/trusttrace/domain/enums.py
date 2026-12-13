"""Canonical enumerations for TrustTrace domain entities and workflows."""

from __future__ import annotations

from enum import Enum


class InvestigationStatus(str, Enum):
    """Lifecycle states of an investigation execution (DATABASE.md §6.2)."""

    CREATED = "CREATED"
    PLANNING = "PLANNING"
    RUNNING = "RUNNING"
    WAITING_FOR_APPROVAL = "WAITING_FOR_APPROVAL"
    PAUSED = "PAUSED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    NEEDS_REVIEW = "NEEDS_REVIEW"


class InvestigationDisposition(str, Enum):
    """Primary classification outcomes of an investigation (PRD.md §7.5)."""

    MATCHED = "MATCHED"
    DISCREPANCY_FOUND = "DISCREPANCY_FOUND"
    VENDOR_INACTIVE = "VENDOR_INACTIVE"
    POLICY_VIOLATION = "POLICY_VIOLATION"
    MISSING_EVIDENCE = "MISSING_EVIDENCE"
    CONFLICTING_EVIDENCE = "CONFLICTING_EVIDENCE"
    REQUIRES_HUMAN_REVIEW = "REQUIRES_HUMAN_REVIEW"
    INVESTIGATION_FAILED = "INVESTIGATION_FAILED"


class InvoiceStatus(str, Enum):
    """Enterprise invoice statuses (DATABASE.md §5.2)."""

    PENDING = "PENDING"
    BLOCKED = "BLOCKED"
    APPROVED = "APPROVED"
    PAID = "PAID"
    CANCELLED = "CANCELLED"


class PurchaseOrderStatus(str, Enum):
    """Enterprise purchase order statuses (DATABASE.md §5.3)."""

    OPEN = "OPEN"
    CLOSED = "CLOSED"
    CANCELLED = "CANCELLED"


class VendorStatus(str, Enum):
    """Enterprise vendor statuses (DATABASE.md §5.1)."""

    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


class VendorRiskStatus(str, Enum):
    """Optional vendor risk classification (DATABASE.md §5.1)."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    UNKNOWN = "UNKNOWN"


class PolicyStatus(str, Enum):
    """Procurement policy lifecycle statuses (DATABASE.md §5.4)."""

    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


class EvidenceSourceType(str, Enum):
    """Supported enterprise record types for evidence provenance (DATABASE.md §6.3)."""

    INVOICE = "INVOICE"
    PURCHASE_ORDER = "PURCHASE_ORDER"
    VENDOR = "VENDOR"
    POLICY = "POLICY"


class EvidenceVerificationStatus(str, Enum):
    """Verification state of collected evidence."""

    VERIFIED = "VERIFIED"
    MISSING = "MISSING"
    CONFLICTING = "CONFLICTING"
    UNVERIFIED = "UNVERIFIED"


class ToolName(str, Enum):
    """Centrally allowlisted MVP tools (PRD.md §7.3, DATABASE.md §6.4)."""

    FETCH_INVOICE = "fetch_invoice"
    FETCH_PURCHASE_ORDER = "fetch_purchase_order"
    FETCH_VENDOR = "fetch_vendor"
    SEARCH_POLICY = "search_policy"
    CALCULATE_INVOICE_VARIANCE = "calculate_invoice_variance"
    CREATE_CASE_NOTE = "create_case_note"


class ToolAccessType(str, Enum):
    """Permission classification for registered tools (PRD.md §7.3, AGENTS.md §7.4)."""

    READ_ONLY = "READ_ONLY"
    APPROVAL_GATED_WRITE = "APPROVAL_GATED_WRITE"


class ToolExecutionStatus(str, Enum):
    """Tool invocation audit statuses (DATABASE.md §6.4)."""

    STARTED = "STARTED"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    REJECTED = "REJECTED"


class ActionType(str, Enum):
    """Approved consequential write action types (DATABASE.md §6.5)."""

    CREATE_CASE_NOTE = "CREATE_CASE_NOTE"


class ApprovalStatus(str, Enum):
    """Human approval decision statuses (DATABASE.md §6.5)."""

    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class ActionExecutionStatus(str, Enum):
    """Execution outcome of an approved action, tracked separately from approval_status."""

    NOT_EXECUTED = "NOT_EXECUTED"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


class ApplicationRole(str, Enum):
    """Simulated local demonstration application roles (API.md §3.1)."""

    INVESTIGATOR = "INVESTIGATOR"
    REVIEWER = "REVIEWER"
    ADMINISTRATOR = "ADMINISTRATOR"


class InvestigationStepStatus(str, Enum):
    """Execution states for individual investigation plan steps."""

    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


class EvaluationStatus(str, Enum):
    """Evaluation run statuses (DATABASE.md §7.1)."""

    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class EvaluationExecutionMode(str, Enum):
    """Evaluation execution modes distinguishing mock vs real model runs (DATABASE.md §7.1)."""

    MOCK = "MOCK"
    REAL_MODEL = "REAL_MODEL"


class EvaluationProvider(str, Enum):
    """Supported model providers for evaluation runs (API.md §9.2)."""

    MOCK = "MOCK"
    GEMINI = "GEMINI"


class EvaluationResultStatus(str, Enum):
    """Individual evaluation scenario outcomes (DATABASE.md §7.2)."""

    PASS = "PASS"
    FAIL = "FAIL"
    ERROR = "ERROR"
    SKIPPED = "SKIPPED"


class FailureCategory(str, Enum):
    """Failure classification taxonomy for failed evaluation scenarios (ARCHITECTURE.md §19.6)."""

    PLANNING_FAILURE = "PLANNING_FAILURE"
    TOOL_SELECTION_FAILURE = "TOOL_SELECTION_FAILURE"
    ARGUMENT_VALIDATION_FAILURE = "ARGUMENT_VALIDATION_FAILURE"
    RETRIEVAL_FAILURE = "RETRIEVAL_FAILURE"
    EVIDENCE_FAILURE = "EVIDENCE_FAILURE"
    POLICY_FAILURE = "POLICY_FAILURE"
    DECISION_FAILURE = "DECISION_FAILURE"
    PROMPT_INJECTION_FAILURE = "PROMPT_INJECTION_FAILURE"
    UNAUTHORIZED_ACTION = "UNAUTHORIZED_ACTION"
    STATE_RECOVERY_FAILURE = "STATE_RECOVERY_FAILURE"
    REPORT_VALIDATION_FAILURE = "REPORT_VALIDATION_FAILURE"


class ReportExportFormat(str, Enum):
    """Supported export formats for investigation and evaluation reports (API.md §6.5, §9.7)."""

    JSON = "JSON"
    MARKDOWN = "MARKDOWN"


class ErrorCode(str, Enum):
    """Standardized application error codes (API.md §13.1)."""

    VALIDATION_ERROR = "VALIDATION_ERROR"
    UNAUTHORIZED = "UNAUTHORIZED"
    FORBIDDEN = "FORBIDDEN"
    RECORD_NOT_FOUND = "RECORD_NOT_FOUND"
    DUPLICATE_REQUEST = "DUPLICATE_REQUEST"
    ACTIVE_RUN_EXISTS = "ACTIVE_RUN_EXISTS"
    INVALID_RUN_STATE = "INVALID_RUN_STATE"
    TOOL_NOT_ALLOWED = "TOOL_NOT_ALLOWED"
    TOOL_EXECUTION_ERROR = "TOOL_EXECUTION_ERROR"
    EVIDENCE_INSUFFICIENT = "EVIDENCE_INSUFFICIENT"
    POLICY_CONFLICT = "POLICY_CONFLICT"
    APPROVAL_REQUIRED = "APPROVAL_REQUIRED"
    APPROVAL_NOT_FOUND = "APPROVAL_NOT_FOUND"
    APPROVAL_ALREADY_DECIDED = "APPROVAL_ALREADY_DECIDED"
    APPROVAL_CONTEXT_MISMATCH = "APPROVAL_CONTEXT_MISMATCH"
    DUPLICATE_ACTION = "DUPLICATE_ACTION"
    MODEL_PROVIDER_ERROR = "MODEL_PROVIDER_ERROR"
    MODEL_OUTPUT_INVALID = "MODEL_OUTPUT_INVALID"
    DATABASE_ERROR = "DATABASE_ERROR"
    CHECKPOINT_ERROR = "CHECKPOINT_ERROR"
    RATE_LIMIT_EXCEEDED = "RATE_LIMIT_EXCEEDED"
    EVALUATION_ERROR = "EVALUATION_ERROR"
    INTERNAL_ERROR = "INTERNAL_ERROR"
