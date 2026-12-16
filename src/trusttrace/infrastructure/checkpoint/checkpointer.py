"""Persistent LangGraph SQLite checkpointer adapter with isolated connection ownership."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from langgraph.checkpoint.base import BaseCheckpointSaver, CheckpointTuple
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite import SqliteSaver

from trusttrace.config import get_settings
from trusttrace.domain.exceptions import DomainValidationError, StateRecoveryError
from trusttrace.domain.policies import validate_non_empty_str

# Explicit allowlist for msgpack checkpoint deserialization (AGENTS.md §9.5).
ALLOWED_MSGPACK_MODULES: tuple[tuple[str, str], ...] = (
    # Domain enums
    ("trusttrace.domain.enums", "ActionExecutionStatus"),
    ("trusttrace.domain.enums", "ActionType"),
    ("trusttrace.domain.enums", "ApplicationRole"),
    ("trusttrace.domain.enums", "ApprovalStatus"),
    ("trusttrace.domain.enums", "ErrorCode"),
    ("trusttrace.domain.enums", "EvidenceSourceType"),
    ("trusttrace.domain.enums", "EvidenceVerificationStatus"),
    ("trusttrace.domain.enums", "InvestigationDisposition"),
    ("trusttrace.domain.enums", "InvestigationStatus"),
    ("trusttrace.domain.enums", "InvestigationStepStatus"),
    ("trusttrace.domain.enums", "InvoiceStatus"),
    ("trusttrace.domain.enums", "PolicyStatus"),
    ("trusttrace.domain.enums", "PurchaseOrderStatus"),
    ("trusttrace.domain.enums", "ToolAccessType"),
    ("trusttrace.domain.enums", "ToolExecutionStatus"),
    ("trusttrace.domain.enums", "ToolName"),
    ("trusttrace.domain.enums", "VendorRiskStatus"),
    ("trusttrace.domain.enums", "VendorStatus"),
    # Domain models
    ("trusttrace.domain.models.approval", "ApprovalDecision"),
    ("trusttrace.domain.models.approval", "ApprovalRequest"),
    ("trusttrace.domain.models.approval", "ApprovedActionPayload"),
    ("trusttrace.domain.models.approval", "CaseNote"),
    ("trusttrace.domain.models.evidence", "EvidenceRecord"),
    ("trusttrace.domain.models.evidence", "EvidenceReference"),
    ("trusttrace.domain.models.evidence", "ToolExecutionEvent"),
    ("trusttrace.domain.models.evidence", "ToolInput"),
    ("trusttrace.domain.models.evidence", "ToolOutput"),
    ("trusttrace.domain.models.investigation", "ActorContext"),
    ("trusttrace.domain.models.investigation", "AgentStateModel"),
    ("trusttrace.domain.models.investigation", "InvestigationCase"),
    ("trusttrace.domain.models.investigation", "InvestigationExecution"),
    ("trusttrace.domain.models.investigation", "InvestigationFinding"),
    ("trusttrace.domain.models.investigation", "InvestigationPlan"),
    ("trusttrace.domain.models.investigation", "InvestigationReport"),
    ("trusttrace.domain.models.investigation", "InvestigationRequest"),
    ("trusttrace.domain.models.investigation", "InvestigationStep"),
    ("trusttrace.domain.models.investigation", "ParsedRequest"),
    ("trusttrace.domain.models.invoice", "Invoice"),
    ("trusttrace.domain.models.invoice", "InvoiceVariance"),
    ("trusttrace.domain.models.policy", "PolicyEvaluationResult"),
    ("trusttrace.domain.models.policy", "ProcurementPolicy"),
    ("trusttrace.domain.models.purchase_order", "PurchaseOrder"),
    ("trusttrace.domain.models.vendor", "Vendor"),
    # Service structured results stored in graph state
    ("trusttrace.services.decision_engine", "DecisionResult"),
    ("trusttrace.services.evidence_verifier", "EvidenceItemVerification"),
    ("trusttrace.services.evidence_verifier", "EvidenceVerificationResult"),
)


class CheckpointManager:
    """Manages the lifecycle and thread identity of TrustTrace's LangGraph checkpointer.

    Maintains separate SQLite connection ownership from application repositories and
    delegates checkpoint schema creation exclusively to `SqliteSaver.setup()`.
    """

    def __init__(
        self,
        db_path: Path | str | None = None,
        *,
        in_memory: bool = False,
    ) -> None:
        self._in_memory = in_memory
        self._conn: sqlite3.Connection | None = None
        self._closed = False
        self._serde = JsonPlusSerializer(
            pickle_fallback=False,
            allowed_msgpack_modules=ALLOWED_MSGPACK_MODULES,
        )

        if in_memory:
            self._db_path = ":memory:"
            self._saver: BaseCheckpointSaver = MemorySaver(serde=self._serde)
            return

        resolved_path = str(db_path if db_path is not None else get_settings().db_path)
        self._db_path = resolved_path
        is_mem_uri = resolved_path == ":memory:" or resolved_path.startswith("file::memory:")

        try:
            if not is_mem_uri:
                Path(resolved_path).parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(
                resolved_path,
                timeout=5.0,
                check_same_thread=False,
            )
            conn.execute("PRAGMA busy_timeout = 5000;")
            if not is_mem_uri:
                conn.execute("PRAGMA journal_mode = WAL;")
            saver = SqliteSaver(conn, serde=self._serde)
            saver.setup()
            self._conn = conn
            self._saver = saver
        except sqlite3.Error as exc:
            if self._conn is not None:
                self._conn.close()
                self._conn = None
            raise StateRecoveryError(
                "Failed to initialize LangGraph SQLite checkpointer.",
                details={"sqlite_error": type(exc).__name__},
            ) from exc

    @property
    def saver(self) -> BaseCheckpointSaver:
        """Return the active LangGraph checkpointer saver."""
        if self._closed:
            raise StateRecoveryError("CheckpointManager has already been closed.")
        return self._saver

    @property
    def is_in_memory(self) -> bool:
        """Return True if using the in-memory MemorySaver."""
        return self._in_memory

    @staticmethod
    def thread_id_for_run(run_id: str) -> str:
        """Map an investigation run_id deterministically to its LangGraph thread_id."""
        try:
            return validate_non_empty_str(run_id, "run_id", max_length=128)
        except ValueError as exc:
            raise DomainValidationError(str(exc), details={"field": "run_id"}) from exc

    def config_for_run(self, run_id: str) -> dict[str, dict[str, str]]:
        """Build the LangGraph RunnableConfig bound strictly to run_id."""
        return {"configurable": {"thread_id": self.thread_id_for_run(run_id)}}

    def get_checkpoint_tuple(self, run_id: str) -> CheckpointTuple | None:
        """Retrieve the latest checkpoint tuple for run_id, or None if unavailable."""
        try:
            return self.saver.get_tuple(self.config_for_run(run_id))
        except sqlite3.Error as exc:
            raise StateRecoveryError(
                f"Failed to read checkpoint for run '{run_id}'.",
                details={"run_id": run_id, "sqlite_error": type(exc).__name__},
            ) from exc

    def has_checkpoint(self, run_id: str) -> bool:
        """Return True when a valid checkpoint exists for run_id."""
        return self.get_checkpoint_tuple(run_id) is not None

    def close(self) -> None:
        """Close the checkpointer-owned SQLite connection safely and idempotently."""
        if self._closed:
            return
        self._closed = True
        if self._conn is not None:
            try:
                self._conn.close()
            finally:
                self._conn = None

    def __enter__(self) -> CheckpointManager:
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        self.close()


def create_sqlite_checkpointer(
    db_path: Path | str | None = None,
    *,
    in_memory: bool = False,
) -> CheckpointManager:
    """Create and initialize a CheckpointManager."""
    return CheckpointManager(db_path=db_path, in_memory=in_memory)
