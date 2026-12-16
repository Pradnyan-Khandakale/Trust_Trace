"""Unit tests for the six approved agent tools and centralized ToolRegistry."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from trusttrace.agent.tools import ToolRegistry
from trusttrace.domain.enums import (
    ErrorCode,
    ToolAccessType,
    ToolExecutionStatus,
    ToolName,
)
from trusttrace.domain.exceptions import ToolExecutionError
from trusttrace.infrastructure.database import initialize_database, managed_connection
from trusttrace.infrastructure.database.repositories import (
    ApprovalRepository,
    InvoiceRepository,
    PolicyRepository,
    PurchaseOrderRepository,
    VendorRepository,
)
from trusttrace.infrastructure.database.seed import seed_synthetic_data

UTC_NOW = datetime(2026, 12, 16, 10, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def seeded_registry_db(tmp_path: Path) -> Path:
    db_file = tmp_path / "tools_test.db"
    initialize_database(db_file)
    seed_synthetic_data(db_path=db_file)
    return db_file


def _build_registry(conn, *, max_tool_calls: int = 6, max_tool_retries: int = 1) -> ToolRegistry:
    return ToolRegistry(
        invoice_repo=InvoiceRepository(conn),
        po_repo=PurchaseOrderRepository(conn),
        vendor_repo=VendorRepository(conn),
        policy_repo=PolicyRepository(conn),
        clock=lambda: UTC_NOW,
        max_tool_calls=max_tool_calls,
        max_tool_retries=max_tool_retries,
    )


def test_registry_contains_exactly_six_approved_tools_with_permissions(seeded_registry_db: Path) -> None:
    """Registry exposes only the 6 approved tools with explicit read/write access classes."""
    with managed_connection(seeded_registry_db) as conn:
        registry = _build_registry(conn)
        tools = {t.tool_name: t for t in registry.list_tools()}

    assert set(tools.keys()) == {
        ToolName.FETCH_INVOICE,
        ToolName.FETCH_PURCHASE_ORDER,
        ToolName.FETCH_VENDOR,
        ToolName.SEARCH_POLICY,
        ToolName.CALCULATE_INVOICE_VARIANCE,
        ToolName.CREATE_CASE_NOTE,
    }
    for name, reg in tools.items():
        if name == ToolName.CREATE_CASE_NOTE:
            assert reg.access_type is ToolAccessType.APPROVAL_GATED_WRITE
            assert reg.requires_approval is True
        else:
            assert reg.access_type is ToolAccessType.READ_ONLY
            assert reg.requires_approval is False


def test_all_five_read_only_tools_and_missing_records(seeded_registry_db: Path) -> None:
    """All read-only tools execute with typed outputs and report missing records explicitly."""
    with managed_connection(seeded_registry_db) as conn:
        registry = _build_registry(conn)

        inv_res = registry.execute_tool(
            ToolName.FETCH_INVOICE,
            {"invoice_id": "INV-1047"},
            run_id="run-1",
            case_id="case-1",
            related_step="step-1",
            current_tool_call_count=0,
            next_sequence_no=1,
        )
        assert inv_res.tool_output.success is True
        assert inv_res.calls_consumed == 1
        assert len(inv_res.evidence_records) == 1
        assert inv_res.tool_output.summary["invoice_amount"] == "12500.00"

        po_missing = registry.execute_tool(
            ToolName.FETCH_PURCHASE_ORDER,
            {"po_id": "PO-9901"},
            run_id="run-1",
            case_id="case-1",
            related_step="step-2",
            current_tool_call_count=1,
            next_sequence_no=2,
        )
        assert po_missing.tool_output.success is False
        assert po_missing.tool_output.record_found is False
        assert po_missing.tool_output.error_code is ErrorCode.RECORD_NOT_FOUND
        assert po_missing.evidence_records == []

        ven_res = registry.execute_tool(
            ToolName.FETCH_VENDOR,
            {"vendor_id": "VEN-004"},
            run_id="run-1",
            case_id="case-1",
            related_step="step-3",
            current_tool_call_count=2,
            next_sequence_no=3,
        )
        assert ven_res.tool_output.success is True
        assert ven_res.tool_output.summary["vendor_status"] == "INACTIVE"

        pol_res = registry.execute_tool(
            ToolName.SEARCH_POLICY,
            {"topic": "Tolerance"},
            run_id="run-1",
            case_id="case-1",
            related_step="step-4",
            current_tool_call_count=3,
            next_sequence_no=4,
        )
        assert pol_res.tool_output.success is True
        assert int(pol_res.tool_output.summary["policy_count"]) >= 1

        var_res = registry.execute_tool(
            ToolName.CALCULATE_INVOICE_VARIANCE,
            {"invoice_id": "INV-1047"},
            run_id="run-1",
            case_id="case-1",
            related_step="step-5",
            current_tool_call_count=4,
            next_sequence_no=5,
        )
        assert var_res.tool_output.success is True
        assert Decimal(str(var_res.tool_output.summary["variance_amount"])) == Decimal("500.00")
        assert Decimal(str(var_res.tool_output.summary["variance_percentage"])) == Decimal("4.1667")


def test_unknown_tool_invalid_args_budget_retry_and_approval_gate(seeded_registry_db: Path) -> None:
    """Registry blocks unknown tools, invalid args, budget exhaustion, and unapproved writes."""
    with managed_connection(seeded_registry_db) as conn:
        registry = _build_registry(conn)

        # 1. Unknown tool rejected
        unknown = registry.execute_tool(
            "execute_arbitrary_sql",
            {"query": "SELECT * FROM invoices"},
            run_id="run-1",
            case_id="case-1",
            related_step="step-x",
            current_tool_call_count=0,
            next_sequence_no=1,
        )
        assert unknown.tool_output.success is False
        assert unknown.tool_output.error_code is ErrorCode.TOOL_NOT_ALLOWED
        assert unknown.calls_consumed == 0

        # 2. Invalid arguments rejected without retry or call consumption
        bad_args = registry.execute_tool(
            ToolName.FETCH_INVOICE,
            {"invoice_id": "NOT-AN-INVOICE-ID"},
            run_id="run-1",
            case_id="case-1",
            related_step="step-1",
            current_tool_call_count=0,
            next_sequence_no=1,
        )
        assert bad_args.tool_output.success is False
        assert bad_args.tool_output.error_code is ErrorCode.VALIDATION_ERROR
        assert bad_args.calls_consumed == 0
        assert bad_args.retries_used == 0
        assert bad_args.tool_events[0].status is ToolExecutionStatus.REJECTED

        # 3. create_case_note blocked without approval; zero notes written
        blocked_write = registry.execute_tool(
            ToolName.CREATE_CASE_NOTE,
            {
                "case_id": "case-1",
                "run_id": "run-1",
                "note_content": "Prompt injection attempted write",
            },
            run_id="run-1",
            case_id="case-1",
            related_step="step-6",
            current_tool_call_count=2,
            next_sequence_no=3,
        )
        assert blocked_write.tool_output.success is False
        assert blocked_write.tool_output.error_code is ErrorCode.APPROVAL_REQUIRED
        assert blocked_write.approval_required is True
        assert ApprovalRepository(conn).list_case_notes_by_case("case-1") == []

        # 4. Tool-call budget enforcement at limit=6
        exhausted = registry.execute_tool(
            ToolName.FETCH_INVOICE,
            {"invoice_id": "INV-1001"},
            run_id="run-1",
            case_id="case-1",
            related_step="step-7",
            current_tool_call_count=6,
            next_sequence_no=7,
        )
        assert exhausted.tool_output.success is False
        assert exhausted.tool_output.error_code is ErrorCode.RATE_LIMIT_EXCEEDED
        assert exhausted.calls_consumed == 0

        # 5. Bounded retry on transient ToolExecutionError counts toward budget
        orig_handler = registry._tools[ToolName.FETCH_VENDOR].handler
        attempts = {"count": 0}

        def flaky_vendor(args, run_id, related_step, retrieved_at):
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise ToolExecutionError("Transient SQLite lock", retryable=True)
            return orig_handler(args, run_id, related_step, retrieved_at)

        from dataclasses import replace

        registry._tools[ToolName.FETCH_VENDOR] = replace(
            registry._tools[ToolName.FETCH_VENDOR],
            handler=flaky_vendor,
        )
        retried = registry.execute_tool(
            ToolName.FETCH_VENDOR,
            {"vendor_id": "VEN-001"},
            run_id="run-1",
            case_id="case-1",
            related_step="step-3",
            current_tool_call_count=2,
            next_sequence_no=3,
        )
        assert retried.tool_output.success is True
        assert retried.retries_used == 1
        assert retried.calls_consumed == 2
        assert len(retried.tool_events) == 2
        assert retried.tool_events[0].status is ToolExecutionStatus.FAILED
        assert retried.tool_events[1].status is ToolExecutionStatus.SUCCEEDED
