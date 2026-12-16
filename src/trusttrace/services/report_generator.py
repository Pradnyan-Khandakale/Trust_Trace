"""Deterministic investigation report builder and renderer (PRD.md §7.10, API.md §6.4-6.5)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import datetime

from trusttrace.domain.enums import ActionExecutionStatus, ApprovalStatus
from trusttrace.domain.exceptions import EvidenceValidationError
from trusttrace.domain.models.approval import ApprovalRequest, CaseNote
from trusttrace.domain.models.evidence import EvidenceRecord, EvidenceReference
from trusttrace.domain.models.investigation import InvestigationReport
from trusttrace.services.decision_engine import DecisionResult
from trusttrace.services.evidence_verifier import EvidenceVerificationResult
from trusttrace.utils.datetime_utils import format_utc_iso, utc_now


class ReportGenerator:
    """Constructs reproducible, citation-validated InvestigationReport records."""

    def __init__(self, *, clock: Callable[[], datetime] | None = None) -> None:
        self._clock = clock or utc_now

    def generate(
        self,
        *,
        run_id: str,
        case_id: str,
        invoice_id: str,
        decision: DecisionResult,
        verification: EvidenceVerificationResult,
        evidence_records: Sequence[EvidenceRecord],
        generated_at: datetime | None = None,
        provider: str = "DETERMINISTIC",
        is_mock_mode: bool = True,
        approval: ApprovalRequest | None = None,
        case_note: CaseNote | None = None,
    ) -> InvestigationReport:
        """Build and validate a structured InvestigationReport without inventing facts or citations."""
        if verification.run_id != run_id:
            raise EvidenceValidationError(
                f"Verification result run_id '{verification.run_id}' does not match '{run_id}'."
            )

        supplied_ids: set[str] = set()
        evidence_references: list[EvidenceReference] = []
        for record in evidence_records:
            if record.run_id != run_id:
                raise EvidenceValidationError(
                    f"Evidence '{record.evidence_id}' belongs to run '{record.run_id}', not '{run_id}'."
                )
            if record.evidence_id not in supplied_ids:
                supplied_ids.add(record.evidence_id)
                evidence_references.append(
                    EvidenceReference(
                        evidence_id=record.evidence_id,
                        source_type=record.source_type,
                        source_id=record.source_id,
                        related_step=record.related_step,
                    )
                )

        # Validate every finding citation against supplied evidence records before report creation.
        for finding in decision.findings:
            missing = [eid for eid in finding.evidence_ids if eid not in supplied_ids]
            if missing:
                raise EvidenceValidationError(
                    f"Finding '{finding.finding_id}' cites unverified or unsupplied evidence IDs: "
                    f"{', '.join(missing)}.",
                    details={"finding_id": finding.finding_id},
                )

        limitations = list(decision.limitations)
        if verification.has_unverified:
            limitations.append(
                f"Unverified evidence IDs: {', '.join(verification.unverified_evidence_ids)}."
            )
        if verification.has_conflicts:
            limitations.append(
                f"Conflicting evidence detected: {'; '.join(verification.conflict_details)}."
            )
        if verification.missing_requirements:
            limitations.append(
                f"Missing evidence requirements: {', '.join(verification.missing_requirements)}."
            )

        # Never imply a write/approval succeeded unless backed by explicit approval + case note.
        if approval is not None:
            if (
                approval.approval_status == ApprovalStatus.APPROVED
                and approval.execution_status == ActionExecutionStatus.SUCCEEDED
                and case_note is not None
                and case_note.approval_id == approval.approval_id
            ):
                limitations.append(
                    f"Approved case note {case_note.note_id} executed under approval {approval.approval_id}."
                )
            elif approval.approval_status == ApprovalStatus.REJECTED:
                limitations.append(
                    f"Proposed case-note approval {approval.approval_id} was REJECTED; no note was created."
                )
            elif approval.approval_status == ApprovalStatus.PENDING:
                limitations.append(
                    f"Case-note approval {approval.approval_id} is PENDING; no write operation has executed."
                )
            elif approval.execution_status == ActionExecutionStatus.FAILED:
                limitations.append(
                    f"Case-note approval {approval.approval_id} was APPROVED but execution FAILED."
                )
            else:
                limitations.append(
                    f"Case-note approval {approval.approval_id} is {approval.approval_status.value} "
                    f"with execution status {approval.execution_status.value}."
                )

        deduped_limitations = list(dict.fromkeys(limitations))
        timestamp = generated_at or self._clock()

        return InvestigationReport(
            run_id=run_id,
            case_id=case_id,
            invoice_id=invoice_id,
            disposition=decision.disposition,
            summary=decision.summary,
            findings=list(decision.findings),
            evidence_references=evidence_references,
            recommendations=list(decision.recommendations),
            unresolved_questions=list(decision.unresolved_questions),
            limitations=deduped_limitations,
            generated_at=timestamp,
            provider=provider,
            is_mock_mode=is_mock_mode,
        )

    @staticmethod
    def render_json(report: InvestigationReport) -> str:
        """Render a validated InvestigationReport as deterministic formatted JSON."""
        return report.model_dump_json(indent=2)

    @staticmethod
    def render_markdown(report: InvestigationReport) -> str:
        """Render a validated InvestigationReport as human-readable Markdown."""
        lines: list[str] = [
            f"# TrustTrace Investigation Report — {report.invoice_id}",
            "",
            f"- **Run ID:** `{report.run_id}`",
            f"- **Case ID:** `{report.case_id}`",
            f"- **Invoice ID:** `{report.invoice_id}`",
            f"- **Disposition:** `{report.disposition.value}`",
            f"- **Generated At:** `{format_utc_iso(report.generated_at)}`",
            f"- **Provider:** `{report.provider}` (`mock_mode={report.is_mock_mode}`)",
            "",
            "## Executive Summary",
            report.summary,
            "",
            "## Findings",
        ]
        if report.findings:
            for finding in report.findings:
                certainty = "Verified" if finding.is_definitive else "Provisional"
                cites = ", ".join(f"`{eid}`" for eid in finding.evidence_ids)
                lines.append(f"- **[{certainty}]** {finding.summary} (Evidence: {cites})")
        else:
            lines.append("- No verified factual findings recorded.")

        lines.extend(["", "## Recommendations"])
        if report.recommendations:
            for rec in report.recommendations:
                lines.append(f"- {rec}")
        else:
            lines.append("- None.")

        lines.extend(["", "## Unresolved Questions"])
        if report.unresolved_questions:
            for q in report.unresolved_questions:
                lines.append(f"- {q}")
        else:
            lines.append("- None.")

        lines.extend(["", "## Limitations"])
        if report.limitations:
            for lim in report.limitations:
                lines.append(f"- {lim}")
        else:
            lines.append("- None.")

        lines.extend(["", "## Evidence References"])
        if report.evidence_references:
            for ref in report.evidence_references:
                lines.append(
                    f"- `{ref.evidence_id}` — `{ref.source_type.value}:{ref.source_id}` "
                    f"(step: `{ref.related_step}`)"
                )
        else:
            lines.append("- None.")

        return "\n".join(lines)
