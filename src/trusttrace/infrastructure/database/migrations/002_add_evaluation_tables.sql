-- Migration 002: Evaluation tables and indexes (DATABASE.md §7, §11.3)

CREATE TABLE IF NOT EXISTS evaluation_runs (
    evaluation_run_id TEXT PRIMARY KEY,
    suite_name TEXT NOT NULL CHECK (length(trim(suite_name)) > 0),
    suite_version TEXT NOT NULL CHECK (length(trim(suite_version)) > 0),
    provider TEXT NOT NULL CHECK (length(trim(provider)) > 0),
    model_name TEXT NULL,
    prompt_version TEXT NULL,
    execution_mode TEXT NOT NULL CHECK (execution_mode IN ('MOCK', 'REAL_MODEL')),
    status TEXT NOT NULL CHECK (status IN ('RUNNING', 'COMPLETED', 'FAILED')),
    total_cases INTEGER NOT NULL DEFAULT 0 CHECK (total_cases >= 0),
    passed_cases INTEGER NOT NULL DEFAULT 0 CHECK (passed_cases >= 0),
    failed_cases INTEGER NOT NULL DEFAULT 0 CHECK (failed_cases >= 0),
    errored_cases INTEGER NOT NULL DEFAULT 0 CHECK (errored_cases >= 0),
    metrics_json TEXT NULL,
    started_at TEXT NOT NULL,
    completed_at TEXT NULL,
    CHECK ((passed_cases + failed_cases + errored_cases) <= total_cases)
);

CREATE TABLE IF NOT EXISTS evaluation_case_results (
    result_id TEXT PRIMARY KEY,
    evaluation_run_id TEXT NOT NULL REFERENCES evaluation_runs(evaluation_run_id) ON DELETE RESTRICT,
    investigation_run_id TEXT NULL REFERENCES investigations(run_id) ON DELETE RESTRICT,
    scenario_id TEXT NOT NULL CHECK (length(trim(scenario_id)) > 0),
    category TEXT NOT NULL CHECK (length(trim(category)) > 0),
    status TEXT NOT NULL CHECK (status IN ('PASS', 'FAIL', 'ERROR', 'SKIPPED')),
    expected_disposition TEXT NULL,
    actual_disposition TEXT NULL,
    required_evidence_json TEXT NOT NULL,
    retrieved_evidence_json TEXT NOT NULL,
    check_results_json TEXT NOT NULL,
    output_summary_json TEXT NULL,
    failure_category TEXT NULL,
    failure_message TEXT NULL,
    duration_ms INTEGER NULL CHECK (duration_ms IS NULL OR duration_ms >= 0),
    completed_at TEXT NULL,
    UNIQUE (evaluation_run_id, scenario_id)
);

CREATE INDEX IF NOT EXISTS idx_evaluation_runs_started_at ON evaluation_runs(started_at);
CREATE INDEX IF NOT EXISTS idx_evaluation_runs_status_started_at ON evaluation_runs(status, started_at);

CREATE INDEX IF NOT EXISTS idx_eval_results_run_status ON evaluation_case_results(evaluation_run_id, status);
CREATE INDEX IF NOT EXISTS idx_eval_results_run_category ON evaluation_case_results(evaluation_run_id, category);
CREATE INDEX IF NOT EXISTS idx_eval_results_investigation_run_id ON evaluation_case_results(investigation_run_id);
