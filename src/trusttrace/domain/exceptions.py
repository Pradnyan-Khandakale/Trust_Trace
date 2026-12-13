"""Typed domain and application exceptions for TrustTrace."""

from __future__ import annotations

from trusttrace.domain.enums import ErrorCode


class TrustTraceError(Exception):
    """Base exception for structured, user-safe domain and application errors."""

    default_code: ErrorCode = ErrorCode.INTERNAL_ERROR
    default_retryable: bool = False

    def __init__(
        self,
        message: str,
        *,
        error_code: ErrorCode | None = None,
        retryable: bool | None = None,
        details: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.error_code = error_code or self.default_code
        self.retryable = self.default_retryable if retryable is None else retryable
        self.details = dict(details) if details is not None else {}


class DomainValidationError(TrustTraceError):
    """Raised when domain input, schema, or invariant validation fails."""

    default_code = ErrorCode.VALIDATION_ERROR


class RecordNotFoundError(TrustTraceError):
    """Raised when a required enterprise or application record does not exist."""

    default_code = ErrorCode.RECORD_NOT_FOUND


class PolicyConflictError(TrustTraceError):
    """Raised when multiple active applicable policies conflict."""

    default_code = ErrorCode.POLICY_CONFLICT


class InsufficientEvidenceError(TrustTraceError):
    """Raised when mandatory evidence is missing or fails verification."""

    default_code = ErrorCode.EVIDENCE_INSUFFICIENT


class EvidenceValidationError(TrustTraceError):
    """Raised when evidence provenance, consistency, or references are invalid."""

    default_code = ErrorCode.EVIDENCE_INSUFFICIENT


class InvalidStateTransitionError(TrustTraceError):
    """Raised when an investigation or approval attempts an illegal state transition."""

    default_code = ErrorCode.INVALID_RUN_STATE


class ToolExecutionError(TrustTraceError):
    """Raised when a registered tool fails or is disallowed."""

    default_code = ErrorCode.TOOL_EXECUTION_ERROR
    default_retryable = True


class ModelProviderError(TrustTraceError):
    """Raised when the external model provider fails or returns invalid output."""

    default_code = ErrorCode.MODEL_PROVIDER_ERROR
    default_retryable = True


class AuthorizationError(TrustTraceError):
    """Raised when an actor role lacks permission for an operation."""

    default_code = ErrorCode.UNAUTHORIZED


class ApprovalError(TrustTraceError):
    """Base class for human approval workflow failures."""

    default_code = ErrorCode.APPROVAL_CONTEXT_MISMATCH


class ApprovalRequiredError(ApprovalError):
    """Raised when a consequential write is attempted without explicit approval."""

    default_code = ErrorCode.APPROVAL_REQUIRED


class ApprovalRejectedError(ApprovalError):
    """Raised when an operation is blocked because its approval was rejected."""

    default_code = ErrorCode.FORBIDDEN


class DuplicateActionError(ApprovalError):
    """Raised when an approved write operation has already been executed."""

    default_code = ErrorCode.DUPLICATE_ACTION


class PersistenceError(TrustTraceError):
    """Raised when database persistence fails or violates integrity constraints."""

    default_code = ErrorCode.DATABASE_ERROR


class StateRecoveryError(TrustTraceError):
    """Raised when checkpoint or active-run state cannot be safely restored."""

    default_code = ErrorCode.CHECKPOINT_ERROR


class EvaluationError(TrustTraceError):
    """Raised when an evaluation suite or scenario execution fails."""

    default_code = ErrorCode.EVALUATION_ERROR
