"""Unit tests for TrustTrace's persistent LangGraph SQLite checkpointer adapter."""

from __future__ import annotations

import sqlite3
import warnings
from datetime import UTC, datetime
from pathlib import Path

import pytest
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver

from trusttrace.agent.graph import compile_investigation_graph
from trusttrace.agent.providers.mock import MockProvider
from trusttrace.agent.state import create_initial_state
from trusttrace.agent.tools.registry import ToolRegistry
from trusttrace.domain.enums import InvestigationDisposition, InvestigationStatus
from trusttrace.domain.exceptions import DomainValidationError, StateRecoveryError
from trusttrace.infrastructure.checkpoint.checkpointer import (
    ALLOWED_MSGPACK_MODULES,
    CheckpointManager,
    create_sqlite_checkpointer,
)
from trusttrace.infrastructure.database.connection import get_connection
from trusttrace.infrastructure.database.initialize import initialize_database
from trusttrace.infrastructure.database.repositories.approval_repository import ApprovalRepository
from trusttrace.infrastructure.database.repositories.audit_repository import AuditRepository
from trusttrace.infrastructure.database.repositories.evidence_repository import EvidenceRepository
from trusttrace.infrastructure.database.repositories.invoice_repository import InvoiceRepository
from trusttrace.infrastructure.database.repositories.policy_repository import PolicyRepository
from trusttrace.infrastructure.database.repositories.purchase_order_repository import (
    PurchaseOrderRepository,
)
from trusttrace.infrastructure.database.repositories.vendor_repository import VendorRepository
from trusttrace.infrastructure.database.seed import seed_synthetic_data
from trusttrace.services.evidence_verifier import EvidenceVerifier
from trusttrace.services.policy_engine import PolicyEngine


def _fixed_clock() -> datetime:
    return datetime(2026, 5, 1, 12, 0, 0, tzinfo=UTC)


def _setup_seeded_conn(db_path: Path) -> sqlite3.Connection:
    initialize_database(db_path)
    seed_synthetic_data(db_path=db_path)
    return get_connection(db_path)


def _build_compiled_graph(
    conn: sqlite3.Connection,
    checkpointer: CheckpointManager,
    *,
    interrupt_on_approval: bool = False,
    propose_case_note: bool = False,
):
    invoice_repo = InvoiceRepository(conn)
    po_repo = PurchaseOrderRepository(conn)
    vendor_repo = VendorRepository(conn)
    policy_repo = PolicyRepository(conn)
    evidence_repo = EvidenceRepository(conn)
    audit_repo = AuditRepository(conn)
    approval_repo = ApprovalRepository(conn)

    registry = ToolRegistry(
        invoice_repo=invoice_repo,
        po_repo=po_repo,
        vendor_repo=vendor_repo,
        policy_repo=policy_repo,
        audit_repo=audit_repo,
        evidence_repo=evidence_repo,
        clock=_fixed_clock,
    )
    evidence_verifier = EvidenceVerifier(
        invoice_repo=invoice_repo,
        purchase_order_repo=po_repo,
        vendor_repo=vendor_repo,
        policy_repo=policy_repo,
    )
    policy_engine = PolicyEngine(policy_repo, clock=lambda: _fixed_clock().date())
    provider = MockProvider(propose_case_note=propose_case_note)

    return compile_investigation_graph(
        provider=provider,
        tool_registry=registry,
        evidence_verifier=evidence_verifier,
        policy_engine=policy_engine,
        approval_repo=approval_repo,
        interrupt_on_approval=interrupt_on_approval,
        checkpointer=checkpointer.saver,
        clock=_fixed_clock,
    )


def test_sqlite_checkpointer_setup_and_lifecycle(tmp_path: Path) -> None:
    db_path = tmp_path / "nested" / "cp.db"
    manager = create_sqlite_checkpointer(db_path)
    try:
        assert manager.is_in_memory is False
        assert isinstance(manager.saver, SqliteSaver)
        assert db_path.exists()

        # Verify SqliteSaver created its own checkpoint tables independently.
        with sqlite3.connect(db_path) as raw_conn:
            tables = {
                row[0]
                for row in raw_conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table';"
                ).fetchall()
            }
        assert "checkpoints" in tables
        assert "writes" in tables
    finally:
        manager.close()

    # Calling close() again must remain safe and idempotent.
    manager.close()
    with pytest.raises(StateRecoveryError, match="already been closed"):
        _ = manager.saver


def test_in_memory_checkpointer_compatibility() -> None:
    with CheckpointManager(in_memory=True) as manager:
        assert manager.is_in_memory is True
        assert isinstance(manager.saver, MemorySaver)
        assert manager.has_checkpoint("run_mem_1") is False


def test_thread_id_mapping_and_validation(tmp_path: Path) -> None:
    with CheckpointManager(tmp_path / "threads.db") as manager:
        assert manager.thread_id_for_run("run_abc_123") == "run_abc_123"
        assert manager.config_for_run("run_abc_123") == {
            "configurable": {"thread_id": "run_abc_123"}
        }
        with pytest.raises(DomainValidationError):
            manager.thread_id_for_run("   ")
        with pytest.raises(DomainValidationError):
            manager.config_for_run("")


def test_checkpoint_persists_across_separate_instances_without_warnings(tmp_path: Path) -> None:
    db_path = tmp_path / "restart.db"
    conn = _setup_seeded_conn(db_path)

    run_id = "run_cp_persist_001"
    try:
        with CheckpointManager(db_path) as cp1:
            graph1 = _build_compiled_graph(
                conn,
                cp1,
                interrupt_on_approval=True,
                propose_case_note=True,
            )
            initial_state = create_initial_state(
                run_id=run_id,
                case_id="case_cp_persist_001",
                user_request="Investigate INV-1047",
            )
            result = graph1.invoke(initial_state, config=cp1.config_for_run(run_id))
            assert "__interrupt__" in result
            assert result["status"] == InvestigationStatus.WAITING_FOR_APPROVAL
            assert cp1.has_checkpoint(run_id) is True

        # Separate CheckpointManager and compiled graph simulating restart.
        with CheckpointManager(db_path) as cp2:
            assert cp2.has_checkpoint(run_id) is True
            with warnings.catch_warnings(record=True) as captured:
                warnings.simplefilter("always")
                checkpoint_tuple = cp2.get_checkpoint_tuple(run_id)
            unregistered_warnings = [
                str(w.message)
                for w in captured
                if "unregistered type" in str(w.message).lower()
            ]
            assert unregistered_warnings == []
            assert checkpoint_tuple is not None

            graph2 = _build_compiled_graph(
                conn,
                cp2,
                interrupt_on_approval=True,
                propose_case_note=True,
            )
            snapshot = graph2.get_state(cp2.config_for_run(run_id))
            assert snapshot.values["run_id"] == run_id
            assert (
                snapshot.values["decision"]
                == InvestigationDisposition.DISCREPANCY_FOUND
            )
            assert len(snapshot.values["evidence_ledger"]) >= 3
            assert len(snapshot.next) > 0
    finally:
        conn.close()


def test_cross_investigation_checkpoint_isolation(tmp_path: Path) -> None:
    db_path = tmp_path / "isolation.db"
    conn = _setup_seeded_conn(db_path)

    try:
        with CheckpointManager(db_path) as cp:
            graph = _build_compiled_graph(conn, cp)
            state_a = create_initial_state(
                run_id="run_iso_a",
                case_id="case_iso_a",
                user_request="Investigate INV-1001",
            )
            graph.invoke(state_a, config=cp.config_for_run("run_iso_a"))

            assert cp.has_checkpoint("run_iso_a") is True
            assert cp.has_checkpoint("run_iso_b") is False

            tuple_a = cp.get_checkpoint_tuple("run_iso_a")
            tuple_b = cp.get_checkpoint_tuple("run_iso_b")
            assert tuple_a is not None
            assert tuple_b is None
            assert cp.thread_id_for_run("run_iso_a") != cp.thread_id_for_run("run_iso_b")
    finally:
        conn.close()


def test_allowed_msgpack_modules_excludes_pickle_fallback(tmp_path: Path) -> None:
    with CheckpointManager(tmp_path / "serde.db") as cp:
        assert len(ALLOWED_MSGPACK_MODULES) >= 20
        assert cp._serde.pickle_fallback is False  # noqa: SLF001
