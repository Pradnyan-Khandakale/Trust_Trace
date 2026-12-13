"""Repository for evaluation runs and individual scenario results (DATABASE.md §7.1, §7.2)."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime

from trusttrace.domain.enums import (
    EvaluationExecutionMode,
    EvaluationProvider,
    EvaluationResultStatus,
    EvaluationStatus,
    FailureCategory,
    InvestigationDisposition,
)
from trusttrace.domain.exceptions import RecordNotFoundError, TrustTraceError
from trusttrace.domain.models.evaluation import (
    EvaluationCaseResult,
    EvaluationRun,
    MetricSummary,
)
from trusttrace.infrastructure.database.connection import transaction
from trusttrace.infrastructure.database.repositories._helpers import (
    DEFAULT_PAGE,
    DEFAULT_PAGE_SIZE,
    Page,
    build_page,
    translate_sqlite_error,
    validate_pagination,
)
from trusttrace.utils.datetime_utils import format_utc_iso, parse_utc_iso


class EvaluationRepository:
    """Typed SQLite repository for evaluation_runs and evaluation_case_results."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    @staticmethod
    def _row_to_run(row: sqlite3.Row) -> EvaluationRun:
        metrics = (
            MetricSummary.model_validate_json(row["metrics_json"])
            if row["metrics_json"] is not None
            else None
        )
        return EvaluationRun(
            evaluation_run_id=row["evaluation_run_id"],
            suite_name=row["suite_name"],
            suite_version=row["suite_version"],
            provider=EvaluationProvider(row["provider"]),
            model_name=row["model_name"],
            prompt_version=row["prompt_version"],
            execution_mode=EvaluationExecutionMode(row["execution_mode"]),
            status=EvaluationStatus(row["status"]),
            total_cases=int(row["total_cases"]),
            passed_cases=int(row["passed_cases"]),
            failed_cases=int(row["failed_cases"]),
            errored_cases=int(row["errored_cases"]),
            metrics=metrics,
            started_at=parse_utc_iso(row["started_at"]),
            completed_at=(
                parse_utc_iso(row["completed_at"]) if row["completed_at"] is not None else None
            ),
        )

    @staticmethod
    def _row_to_case_result(row: sqlite3.Row) -> EvaluationCaseResult:
        return EvaluationCaseResult(
            result_id=row["result_id"],
            evaluation_run_id=row["evaluation_run_id"],
            investigation_run_id=row["investigation_run_id"],
            scenario_id=row["scenario_id"],
            category=row["category"],
            status=EvaluationResultStatus(row["status"]),
            expected_disposition=(
                InvestigationDisposition(row["expected_disposition"])
                if row["expected_disposition"] is not None
                else None
            ),
            actual_disposition=(
                InvestigationDisposition(row["actual_disposition"])
                if row["actual_disposition"] is not None
                else None
            ),
            required_evidence=json.loads(row["required_evidence_json"]),
            retrieved_evidence=json.loads(row["retrieved_evidence_json"]),
            check_results=json.loads(row["check_results_json"]),
            output_summary=(
                json.loads(row["output_summary_json"])
                if row["output_summary_json"] is not None
                else None
            ),
            failure_category=(
                FailureCategory(row["failure_category"])
                if row["failure_category"] is not None
                else None
            ),
            failure_message=row["failure_message"],
            duration_ms=int(row["duration_ms"]) if row["duration_ms"] is not None else None,
            completed_at=(
                parse_utc_iso(row["completed_at"]) if row["completed_at"] is not None else None
            ),
        )

    def create_run(self, eval_run: EvaluationRun) -> EvaluationRun:
        """Persist a new evaluation run."""
        metrics_json = eval_run.metrics.model_dump_json() if eval_run.metrics is not None else None
        try:
            with transaction(self._conn):
                self._conn.execute(
                    """
                    INSERT INTO evaluation_runs (
                        evaluation_run_id, suite_name, suite_version, provider,
                        model_name, prompt_version, execution_mode, status,
                        total_cases, passed_cases, failed_cases, errored_cases,
                        metrics_json, started_at, completed_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        eval_run.evaluation_run_id,
                        eval_run.suite_name,
                        eval_run.suite_version,
                        eval_run.provider.value,
                        eval_run.model_name,
                        eval_run.prompt_version,
                        eval_run.execution_mode.value,
                        eval_run.status.value,
                        eval_run.total_cases,
                        eval_run.passed_cases,
                        eval_run.failed_cases,
                        eval_run.errored_cases,
                        metrics_json,
                        format_utc_iso(eval_run.started_at),
                        format_utc_iso(eval_run.completed_at) if eval_run.completed_at is not None else None,
                    ),
                )
            created = self.get_run(eval_run.evaluation_run_id)
            assert created is not None
            return created
        except sqlite3.Error as exc:
            raise translate_sqlite_error(exc, "EvaluationRepository.create_run") from exc

    def update_run(self, eval_run: EvaluationRun) -> EvaluationRun:
        """Update counts, metrics, status, and completion timestamp for an evaluation run."""
        metrics_json = eval_run.metrics.model_dump_json() if eval_run.metrics is not None else None
        try:
            with transaction(self._conn):
                cursor = self._conn.execute(
                    """
                    UPDATE evaluation_runs
                    SET status = ?,
                        total_cases = ?,
                        passed_cases = ?,
                        failed_cases = ?,
                        errored_cases = ?,
                        metrics_json = ?,
                        completed_at = ?
                    WHERE evaluation_run_id = ?
                    """,
                    (
                        eval_run.status.value,
                        eval_run.total_cases,
                        eval_run.passed_cases,
                        eval_run.failed_cases,
                        eval_run.errored_cases,
                        metrics_json,
                        format_utc_iso(eval_run.completed_at) if eval_run.completed_at is not None else None,
                        eval_run.evaluation_run_id,
                    ),
                )
                if cursor.rowcount == 0:
                    raise RecordNotFoundError(
                        f"Evaluation run '{eval_run.evaluation_run_id}' was not found.",
                        details={"evaluation_run_id": eval_run.evaluation_run_id},
                    )
            updated = self.get_run(eval_run.evaluation_run_id)
            assert updated is not None
            return updated
        except TrustTraceError:
            raise
        except sqlite3.Error as exc:
            raise translate_sqlite_error(exc, "EvaluationRepository.update_run") from exc

    def get_run(self, evaluation_run_id: str) -> EvaluationRun | None:
        """Retrieve an evaluation run by ID."""
        row = self._conn.execute(
            """
            SELECT evaluation_run_id, suite_name, suite_version, provider,
                   model_name, prompt_version, execution_mode, status,
                   total_cases, passed_cases, failed_cases, errored_cases,
                   metrics_json, started_at, completed_at
            FROM evaluation_runs
            WHERE evaluation_run_id = ?
            """,
            (evaluation_run_id,),
        ).fetchone()
        return self._row_to_run(row) if row is not None else None

    def get_latest_completed_run(self) -> EvaluationRun | None:
        """Retrieve the most recent COMPLETED evaluation run (API.md §10.3)."""
        row = self._conn.execute(
            """
            SELECT evaluation_run_id, suite_name, suite_version, provider,
                   model_name, prompt_version, execution_mode, status,
                   total_cases, passed_cases, failed_cases, errored_cases,
                   metrics_json, started_at, completed_at
            FROM evaluation_runs
            WHERE status = 'COMPLETED'
            ORDER BY completed_at DESC, started_at DESC
            LIMIT 1
            """
        ).fetchone()
        return self._row_to_run(row) if row is not None else None

    def list_runs(
        self,
        *,
        suite_name: str | None = None,
        provider: EvaluationProvider | None = None,
        execution_mode: EvaluationExecutionMode | None = None,
        status: EvaluationStatus | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        page: int = DEFAULT_PAGE,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> Page[EvaluationRun]:
        """List paginated evaluation runs newest first."""
        page, page_size, offset = validate_pagination(page, page_size)
        clauses: list[str] = []
        params: list[object] = []

        if suite_name is not None:
            clauses.append("suite_name = ?")
            params.append(suite_name)
        if provider is not None:
            clauses.append("provider = ?")
            params.append(provider.value)
        if execution_mode is not None:
            clauses.append("execution_mode = ?")
            params.append(execution_mode.value)
        if status is not None:
            clauses.append("status = ?")
            params.append(status.value)
        if date_from is not None:
            clauses.append("started_at >= ?")
            params.append(format_utc_iso(date_from))
        if date_to is not None:
            clauses.append("started_at <= ?")
            params.append(format_utc_iso(date_to))

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        total_row = self._conn.execute(
            f"SELECT COUNT(*) AS cnt FROM evaluation_runs {where_sql}",
            params,
        ).fetchone()
        total_items = int(total_row["cnt"]) if total_row is not None else 0

        rows = self._conn.execute(
            f"""
            SELECT evaluation_run_id, suite_name, suite_version, provider,
                   model_name, prompt_version, execution_mode, status,
                   total_cases, passed_cases, failed_cases, errored_cases,
                   metrics_json, started_at, completed_at
            FROM evaluation_runs
            {where_sql}
            ORDER BY started_at DESC, evaluation_run_id ASC
            LIMIT ? OFFSET ?
            """,
            [*params, page_size, offset],
        ).fetchall()
        return build_page([self._row_to_run(r) for r in rows], page, page_size, total_items)

    def record_case_result(self, result: EvaluationCaseResult) -> EvaluationCaseResult:
        """Persist an individual evaluation scenario result."""
        output_json = (
            json.dumps(result.output_summary, sort_keys=True)
            if result.output_summary is not None
            else None
        )
        try:
            with transaction(self._conn):
                self._conn.execute(
                    """
                    INSERT INTO evaluation_case_results (
                        result_id, evaluation_run_id, investigation_run_id, scenario_id,
                        category, status, expected_disposition, actual_disposition,
                        required_evidence_json, retrieved_evidence_json, check_results_json,
                        output_summary_json, failure_category, failure_message,
                        duration_ms, completed_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        result.result_id,
                        result.evaluation_run_id,
                        result.investigation_run_id,
                        result.scenario_id,
                        result.category,
                        result.status.value,
                        result.expected_disposition.value if result.expected_disposition is not None else None,
                        result.actual_disposition.value if result.actual_disposition is not None else None,
                        json.dumps(result.required_evidence),
                        json.dumps(result.retrieved_evidence),
                        json.dumps(result.check_results, sort_keys=True),
                        output_json,
                        result.failure_category.value if result.failure_category is not None else None,
                        result.failure_message,
                        result.duration_ms,
                        format_utc_iso(result.completed_at) if result.completed_at is not None else None,
                    ),
                )
            stored = self.get_case_result(result.evaluation_run_id, result.result_id)
            assert stored is not None
            return stored
        except sqlite3.Error as exc:
            raise translate_sqlite_error(exc, "EvaluationRepository.record_case_result") from exc

    def get_case_result(
        self,
        evaluation_run_id: str,
        result_id: str,
    ) -> EvaluationCaseResult | None:
        """Retrieve a specific evaluation case result scoped by evaluation_run_id."""
        row = self._conn.execute(
            """
            SELECT result_id, evaluation_run_id, investigation_run_id, scenario_id,
                   category, status, expected_disposition, actual_disposition,
                   required_evidence_json, retrieved_evidence_json, check_results_json,
                   output_summary_json, failure_category, failure_message,
                   duration_ms, completed_at
            FROM evaluation_case_results
            WHERE evaluation_run_id = ? AND result_id = ?
            """,
            (evaluation_run_id, result_id),
        ).fetchone()
        return self._row_to_case_result(row) if row is not None else None

    def list_case_results(
        self,
        evaluation_run_id: str,
        *,
        status: EvaluationResultStatus | None = None,
        category: str | None = None,
        page: int = DEFAULT_PAGE,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> Page[EvaluationCaseResult]:
        """List scenario results for an evaluation run ordered by scenario_id ascending."""
        page, page_size, offset = validate_pagination(page, page_size)
        clauses = ["evaluation_run_id = ?"]
        params: list[object] = [evaluation_run_id]

        if status is not None:
            clauses.append("status = ?")
            params.append(status.value)
        if category is not None:
            clauses.append("category = ?")
            params.append(category)

        where_sql = f"WHERE {' AND '.join(clauses)}"
        total_row = self._conn.execute(
            f"SELECT COUNT(*) AS cnt FROM evaluation_case_results {where_sql}",
            params,
        ).fetchone()
        total_items = int(total_row["cnt"]) if total_row is not None else 0

        rows = self._conn.execute(
            f"""
            SELECT result_id, evaluation_run_id, investigation_run_id, scenario_id,
                   category, status, expected_disposition, actual_disposition,
                   required_evidence_json, retrieved_evidence_json, check_results_json,
                   output_summary_json, failure_category, failure_message,
                   duration_ms, completed_at
            FROM evaluation_case_results
            {where_sql}
            ORDER BY scenario_id ASC
            LIMIT ? OFFSET ?
            """,
            [*params, page_size, offset],
        ).fetchall()
        return build_page([self._row_to_case_result(r) for r in rows], page, page_size, total_items)
