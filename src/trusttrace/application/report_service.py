"""Report application service for validated report retrieval and export (API.md §6.4-6.5)."""

from __future__ import annotations

from pydantic import ValidationError as PydanticValidationError

from trusttrace.domain.enums import InvestigationStatus, ReportExportFormat
from trusttrace.domain.exceptions import (
    EvidenceValidationError,
    InvalidStateTransitionError,
    RecordNotFoundError,
)
from trusttrace.domain.models.investigation import InvestigationReport
from trusttrace.infrastructure.database.repositories.evidence_repository import EvidenceRepository
from trusttrace.infrastructure.database.repositories.investigation_repository import (
    InvestigationRepository,
)
from trusttrace.services.report_generator import ReportGenerator

REPORTABLE_STATUSES: frozenset[InvestigationStatus] = frozenset(
    {
        InvestigationStatus.COMPLETED,
        InvestigationStatus.NEEDS_REVIEW,
        InvestigationStatus.FAILED,
    }
)


class ReportService:
    """Retrieves and exports persisted InvestigationReports without altering factual findings."""

    def __init__(
        self,
        *,
        investigation_repo: InvestigationRepository,
        evidence_repo: EvidenceRepository,
        report_generator: ReportGenerator | None = None,
    ) -> None:
        self._investigation_repo = investigation_repo
        self._evidence_repo = evidence_repo
        self._report_generator = report_generator or ReportGenerator()

    def get_investigation_report(self, run_id: str) -> InvestigationReport:
        """Retrieve and validate ownership and citations for a completed investigation report."""
        try:
            execution = self._investigation_repo.get_by_run_id(run_id)
        except PydanticValidationError as exc:
            raise EvidenceValidationError(
                f"Persisted report for investigation '{run_id}' failed ownership or citation validation.",
                details={"run_id": run_id},
            ) from exc
        if execution is None:
            raise RecordNotFoundError(
                f"Investigation run '{run_id}' was not found.",
                details={"entity_type": "investigation", "entity_id": run_id},
            )

        if execution.status not in REPORTABLE_STATUSES:
            raise InvalidStateTransitionError(
                f"Investigation '{run_id}' is in status {execution.status.value}; "
                "a final report is not available until execution completes.",
                details={"run_id": run_id, "status": execution.status.value},
            )

        report = execution.final_report
        if report is None:
            raise RecordNotFoundError(
                f"No final report is persisted for investigation '{run_id}'.",
                details={"entity_type": "report", "entity_id": run_id},
            )

        if report.run_id != execution.run_id or report.case_id != execution.case_id:
            raise EvidenceValidationError(
                "Persisted report ownership does not match investigation run_id and case_id.",
                details={"run_id": run_id},
            )

        # Verify evidence references against persisted evidence records where persisted.
        persisted_evidence = self._evidence_repo.list_by_run(run_id, page=1, page_size=100).items
        if persisted_evidence:
            persisted_ids = {ev.evidence_id for ev in persisted_evidence}
            for finding in report.findings:
                missing = [eid for eid in finding.evidence_ids if eid not in persisted_ids]
                if missing:
                    raise EvidenceValidationError(
                        f"Report finding '{finding.finding_id}' cites evidence IDs not persisted "
                        f"for run '{run_id}': {', '.join(missing)}.",
                        details={"run_id": run_id, "finding_id": finding.finding_id},
                    )

        return report

    def export_investigation_report(
        self,
        run_id: str,
        export_format: ReportExportFormat,
    ) -> str:
        """Export a persisted validated report as JSON or Markdown without calling an LLM."""
        report = self.get_investigation_report(run_id)
        if export_format == ReportExportFormat.JSON:
            return self._report_generator.render_json(report)
        return self._report_generator.render_markdown(report)
