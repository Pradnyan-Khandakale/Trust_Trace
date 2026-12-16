"""Application services and clean resource lifecycle wiring for TrustTrace."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from trusttrace.agent.providers import create_model_provider
from trusttrace.agent.providers.base import ModelProvider
from trusttrace.application.approval_service import ApprovalOutcome, ApprovalService
from trusttrace.application.investigation_service import (
    DashboardSummary,
    InvestigationService,
    InvestigationStatusSnapshot,
)
from trusttrace.application.report_service import ReportService
from trusttrace.config.settings import Settings, get_settings
from trusttrace.infrastructure.checkpoint.checkpointer import CheckpointManager
from trusttrace.infrastructure.database.connection import get_connection
from trusttrace.infrastructure.database.initialize import initialize_database
from trusttrace.infrastructure.database.repositories import (
    ApprovalRepository,
    AuditRepository,
    EvidenceRepository,
    InvestigationRepository,
    InvoiceRepository,
    PolicyRepository,
    PurchaseOrderRepository,
    VendorRepository,
)


class TrustTraceAppContext:
    """Lifecycle container wiring application repositories, checkpointer, and services."""

    def __init__(
        self,
        *,
        db_path: Path | str | None = None,
        settings: Settings | None = None,
        provider: ModelProvider | None = None,
        in_memory_checkpointer: bool = False,
        initialize_db: bool = True,
    ) -> None:
        resolved_settings = settings or get_settings()
        target_db = db_path if db_path is not None else resolved_settings.db_path

        if initialize_db:
            initialize_database(target_db)

        self._conn: sqlite3.Connection = get_connection(target_db)
        self._checkpoint_manager = CheckpointManager(
            db_path=target_db,
            in_memory=in_memory_checkpointer,
        )
        self._closed = False

        self.vendor_repo = VendorRepository(self._conn)
        self.po_repo = PurchaseOrderRepository(self._conn)
        self.invoice_repo = InvoiceRepository(self._conn)
        self.policy_repo = PolicyRepository(self._conn)
        self.investigation_repo = InvestigationRepository(self._conn)
        self.evidence_repo = EvidenceRepository(self._conn)
        self.audit_repo = AuditRepository(self._conn)
        self.approval_repo = ApprovalRepository(self._conn)

        resolved_provider = provider or create_model_provider(resolved_settings)

        self.investigation_service = InvestigationService(
            investigation_repo=self.investigation_repo,
            invoice_repo=self.invoice_repo,
            po_repo=self.po_repo,
            vendor_repo=self.vendor_repo,
            policy_repo=self.policy_repo,
            evidence_repo=self.evidence_repo,
            audit_repo=self.audit_repo,
            approval_repo=self.approval_repo,
            checkpoint_manager=self._checkpoint_manager,
            provider=resolved_provider,
            max_tool_calls=resolved_settings.max_tool_calls,
            max_replans=resolved_settings.max_replans,
            max_tool_retries=resolved_settings.max_tool_retries,
        )
        self.approval_service = ApprovalService(
            approval_repo=self.approval_repo,
            investigation_repo=self.investigation_repo,
            audit_repo=self.audit_repo,
            investigation_service=self.investigation_service,
        )
        self.report_service = ReportService(
            investigation_repo=self.investigation_repo,
            evidence_repo=self.evidence_repo,
        )

    @property
    def checkpoint_manager(self) -> CheckpointManager:
        """Return the checkpointer lifecycle manager."""
        return self._checkpoint_manager

    def close(self) -> None:
        """Cleanly close both the checkpointer connection and repository connection."""
        if self._closed:
            return
        self._closed = True
        try:
            self._checkpoint_manager.close()
        finally:
            self._conn.close()

    def __enter__(self) -> TrustTraceAppContext:
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        self.close()


__all__ = [
    "ApprovalOutcome",
    "ApprovalService",
    "DashboardSummary",
    "InvestigationService",
    "InvestigationStatusSnapshot",
    "ReportService",
    "TrustTraceAppContext",
]
