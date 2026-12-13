-- Migration 001: Initial enterprise, application, and system schema (DATABASE.md §5-8, §11)

-- System table
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    applied_at TEXT NOT NULL
);

-- Enterprise data tables
CREATE TABLE IF NOT EXISTS vendors (
    vendor_id TEXT PRIMARY KEY,
    vendor_name TEXT NOT NULL CHECK (length(trim(vendor_name)) > 0),
    vendor_status TEXT NOT NULL CHECK (vendor_status IN ('ACTIVE', 'INACTIVE')),
    risk_status TEXT NULL CHECK (risk_status IS NULL OR risk_status IN ('LOW', 'MEDIUM', 'HIGH', 'UNKNOWN')),
    registered_date TEXT NULL
);

CREATE TABLE IF NOT EXISTS purchase_orders (
    po_id TEXT PRIMARY KEY,
    vendor_id TEXT NOT NULL REFERENCES vendors(vendor_id) ON DELETE RESTRICT,
    po_amount TEXT NOT NULL,
    currency_code TEXT NOT NULL CHECK (length(currency_code) = 3),
    status TEXT NOT NULL CHECK (status IN ('OPEN', 'CLOSED', 'CANCELLED')),
    tolerance_percentage TEXT NULL,
    description TEXT NULL
);

-- Note: invoices.po_id intentionally has NO foreign key to purchase_orders
-- because missing purchase order scenarios must be representable (DATABASE.md §5.2).
CREATE TABLE IF NOT EXISTS invoices (
    invoice_id TEXT PRIMARY KEY,
    vendor_id TEXT NOT NULL REFERENCES vendors(vendor_id) ON DELETE RESTRICT,
    po_id TEXT NOT NULL CHECK (length(trim(po_id)) > 0),
    invoice_date TEXT NOT NULL,
    due_date TEXT NULL,
    invoice_amount TEXT NOT NULL,
    currency_code TEXT NOT NULL CHECK (length(currency_code) = 3),
    status TEXT NOT NULL CHECK (status IN ('PENDING', 'BLOCKED', 'APPROVED', 'PAID', 'CANCELLED')),
    description TEXT NULL
);

CREATE TABLE IF NOT EXISTS policies (
    policy_record_id TEXT PRIMARY KEY,
    policy_id TEXT NOT NULL CHECK (length(trim(policy_id)) > 0),
    policy_name TEXT NOT NULL CHECK (length(trim(policy_name)) > 0),
    policy_version TEXT NOT NULL CHECK (length(trim(policy_version)) > 0),
    policy_text TEXT NOT NULL CHECK (length(trim(policy_text)) > 0),
    effective_date TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('ACTIVE', 'INACTIVE')),
    UNIQUE (policy_id, policy_version)
);

-- Application tables
CREATE TABLE IF NOT EXISTS cases (
    case_id TEXT PRIMARY KEY,
    invoice_id TEXT NOT NULL REFERENCES invoices(invoice_id) ON DELETE RESTRICT,
    created_at TEXT NOT NULL,
    created_by_role TEXT NOT NULL CHECK (created_by_role IN ('INVESTIGATOR', 'REVIEWER', 'ADMINISTRATOR')),
    created_by_label TEXT NULL
);

CREATE TABLE IF NOT EXISTS investigations (
    run_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL UNIQUE REFERENCES cases(case_id) ON DELETE RESTRICT,
    user_request TEXT NOT NULL CHECK (length(trim(user_request)) > 0),
    status TEXT NOT NULL CHECK (
        status IN (
            'CREATED',
            'PLANNING',
            'RUNNING',
            'WAITING_FOR_APPROVAL',
            'PAUSED',
            'COMPLETED',
            'FAILED',
            'NEEDS_REVIEW'
        )
    ),
    disposition TEXT NULL CHECK (
        disposition IS NULL OR disposition IN (
            'MATCHED',
            'DISCREPANCY_FOUND',
            'VENDOR_INACTIVE',
            'POLICY_VIOLATION',
            'MISSING_EVIDENCE',
            'CONFLICTING_EVIDENCE',
            'REQUIRES_HUMAN_REVIEW',
            'INVESTIGATION_FAILED'
        )
    ),
    current_step TEXT NULL,
    plan_json TEXT NULL,
    final_report_json TEXT NULL,
    tool_call_count INTEGER NOT NULL DEFAULT 0 CHECK (tool_call_count >= 0),
    replan_count INTEGER NOT NULL DEFAULT 0 CHECK (replan_count >= 0 AND replan_count <= 1),
    last_error_code TEXT NULL,
    last_error_message TEXT NULL,
    created_at TEXT NOT NULL,
    started_at TEXT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT NULL,
    UNIQUE (run_id, case_id)
);

CREATE TABLE IF NOT EXISTS evidence_records (
    evidence_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES investigations(run_id) ON DELETE RESTRICT,
    source_type TEXT NOT NULL CHECK (source_type IN ('INVOICE', 'PURCHASE_ORDER', 'VENDOR', 'POLICY')),
    source_id TEXT NOT NULL CHECK (length(trim(source_id)) > 0),
    content_snapshot_json TEXT NOT NULL,
    related_step TEXT NOT NULL CHECK (length(trim(related_step)) > 0),
    retrieved_at TEXT NOT NULL,
    UNIQUE (run_id, source_type, source_id)
);

CREATE TABLE IF NOT EXISTS tool_events (
    execution_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES investigations(run_id) ON DELETE RESTRICT,
    sequence_no INTEGER NOT NULL CHECK (sequence_no >= 1),
    tool_call_no INTEGER NOT NULL CHECK (tool_call_no >= 1),
    tool_name TEXT NOT NULL CHECK (
        tool_name IN (
            'fetch_invoice',
            'fetch_purchase_order',
            'fetch_vendor',
            'search_policy',
            'calculate_invoice_variance',
            'create_case_note'
        )
    ),
    input_summary_json TEXT NOT NULL,
    output_summary_json TEXT NULL,
    status TEXT NOT NULL CHECK (status IN ('STARTED', 'SUCCEEDED', 'FAILED', 'REJECTED')),
    error_code TEXT NULL,
    error_message TEXT NULL,
    duration_ms INTEGER NULL CHECK (duration_ms IS NULL OR duration_ms >= 0),
    timestamp TEXT NOT NULL,
    UNIQUE (run_id, sequence_no)
);

CREATE TABLE IF NOT EXISTS approvals (
    approval_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES investigations(run_id) ON DELETE RESTRICT,
    action_type TEXT NOT NULL CHECK (action_type IN ('CREATE_CASE_NOTE')),
    action_payload_json TEXT NOT NULL,
    action_hash TEXT NOT NULL CHECK (length(action_hash) = 64),
    idempotency_key TEXT NOT NULL UNIQUE,
    approval_status TEXT NOT NULL CHECK (approval_status IN ('PENDING', 'APPROVED', 'REJECTED')),
    execution_status TEXT NOT NULL CHECK (execution_status IN ('NOT_EXECUTED', 'SUCCEEDED', 'FAILED')),
    reviewer_id TEXT NULL,
    reviewer_role TEXT NULL CHECK (
        reviewer_role IS NULL OR reviewer_role IN ('INVESTIGATOR', 'REVIEWER', 'ADMINISTRATOR')
    ),
    reviewer_label TEXT NULL,
    decision_reason TEXT NULL,
    created_at TEXT NOT NULL,
    decided_at TEXT NULL,
    executed_at TEXT NULL,
    execution_error TEXT NULL,
    UNIQUE (approval_id, run_id)
);

CREATE TABLE IF NOT EXISTS case_notes (
    note_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases(case_id) ON DELETE RESTRICT,
    run_id TEXT NOT NULL,
    approval_id TEXT NOT NULL UNIQUE,
    note_content TEXT NOT NULL CHECK (length(trim(note_content)) > 0),
    created_at TEXT NOT NULL,
    FOREIGN KEY (run_id, case_id) REFERENCES investigations(run_id, case_id) ON DELETE RESTRICT,
    FOREIGN KEY (approval_id, run_id) REFERENCES approvals(approval_id, run_id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS active_run_lock (
    lock_id INTEGER PRIMARY KEY CHECK (lock_id = 1),
    run_id TEXT NOT NULL UNIQUE REFERENCES investigations(run_id) ON DELETE RESTRICT,
    acquired_at TEXT NOT NULL,
    heartbeat_at TEXT NOT NULL
);

-- Indexes (DATABASE.md §11.1, §11.2)
CREATE INDEX IF NOT EXISTS idx_invoices_vendor_id ON invoices(vendor_id);
CREATE INDEX IF NOT EXISTS idx_invoices_po_id ON invoices(po_id);
CREATE INDEX IF NOT EXISTS idx_invoices_status ON invoices(status);

CREATE INDEX IF NOT EXISTS idx_purchase_orders_vendor_id ON purchase_orders(vendor_id);

CREATE INDEX IF NOT EXISTS idx_policies_status_effective_date ON policies(status, effective_date);

CREATE INDEX IF NOT EXISTS idx_cases_invoice_id ON cases(invoice_id);
CREATE INDEX IF NOT EXISTS idx_cases_created_at ON cases(created_at);

CREATE INDEX IF NOT EXISTS idx_investigations_status_updated_at ON investigations(status, updated_at);

CREATE INDEX IF NOT EXISTS idx_evidence_records_run_id_retrieved_at ON evidence_records(run_id, retrieved_at);

CREATE INDEX IF NOT EXISTS idx_tool_events_run_id_timestamp ON tool_events(run_id, timestamp);

CREATE INDEX IF NOT EXISTS idx_approvals_run_id ON approvals(run_id);
CREATE INDEX IF NOT EXISTS idx_approvals_status_created_at ON approvals(approval_status, created_at);

CREATE INDEX IF NOT EXISTS idx_case_notes_case_id_created_at ON case_notes(case_id, created_at);
