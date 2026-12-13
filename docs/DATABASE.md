# DATABASE.md — TrustTrace
## Database Schema and Data Architecture

**Product:** TrustTrace  
**Version:** 1.0  
**Status:** MVP Database Specification  
**Database:** SQLite  
**Application:** Python  
**Data Validation:** Pydantic  
**Agent Persistence:** LangGraph SQLite Checkpointer  
**Architecture:** Modular Monolith

---

# 1. Database Design Objectives

The TrustTrace database must provide reliable persistence for enterprise investigation records, agent execution, evidence provenance, approval operations, and evaluation results.

The database must support all user journeys and functional requirements defined in PRD.md and ARCHITECTURE.md.

The primary design objectives are:

1. Preserve enterprise records used during investigations.
2. Associate every investigation with a unique case and execution ID.
3. Maintain evidence provenance.
4. Store auditable tool execution history.
5. Support interruption and resumption of long-running investigations.
6. Enforce approval and idempotency constraints.
7. Persist evaluation runs and individual test outcomes.
8. Isolate investigation state.
9. Minimize unnecessary data duplication.
10. Remain simple enough to run locally without external database infrastructure.

The MVP will use one SQLite database file with logically separated application, enterprise, evaluation, and LangGraph checkpoint data.

---

# 2. Database Technology

## 2.1 Selected Database: SQLite

SQLite is the primary database for TrustTrace MVP.

### Rationale

- Supports local development without database server infrastructure.
- Provides transactional writes.
- Supports foreign-key constraints.
- Supports indexes and uniqueness constraints.
- Supports concurrent read operations appropriate for the MVP.
- Works with LangGraph checkpoint persistence.
- Simplifies application setup and testing.
- Is sufficient for synthetic enterprise datasets and one active investigation.

### Database Location

Default path:

`data/trusttrace.db`

The path must be configurable through environment variables.

### Database Configuration

The application must configure:

| Setting | Requirement |
|---|---|
| Foreign keys | Enabled |
| Journal mode | WAL where supported |
| Busy timeout | Configured |
| Transactions | Explicit for multi-step writes |
| SQL parameters | Parameterized queries only |
| Schema versions | Tracked through migrations |
| Monetary calculations | Decimal-safe |
| JSON validation | Application-level Pydantic validation |

The application must not assume that SQLite provides native `DATETIME`, `BOOLEAN`, or fixed-precision `DECIMAL` types.

## 2.2 SQLite Storage Type Conventions

Use the following conventions throughout the schema.

| Logical type | SQLite storage type | Convention |
|---|---|---|
| Identifier | TEXT | UUID or stable business identifier |
| Short string | TEXT | Human-readable value |
| Long text | TEXT | Descriptions and reports |
| Integer | INTEGER | Counts and sequence numbers |
| Boolean | INTEGER | 0 or 1 |
| Date | TEXT | ISO 8601 date, `YYYY-MM-DD` |
| Timestamp | TEXT | ISO 8601 UTC timestamp |
| Monetary amount | TEXT | Canonical decimal string |
| Percentage | TEXT | Canonical decimal string |
| JSON object/array | TEXT | Validated JSON document |

All timestamps must be stored in UTC.

The UI may convert timestamps into the user's local timezone for display.

## 2.3 Monetary Data

Financial values must use decimal-safe representations.

Store currency amounts as canonical decimal strings in SQLite and convert them to Python `Decimal` values before calculations.

Example:

- `12500.00`
- `999.50`
- `0.00`

Do not use SQLite floating-point values or Python binary floating-point arithmetic for invoice calculations.

Every monetary record must contain a currency code.

Comparisons must be rejected or escalated when currencies are incompatible.

---

# 3. Database Organization

The database contains four logical groups.

## 3.1 Enterprise Data

Stores the synthetic records investigated by TrustTrace.

- `invoices`
- `purchase_orders`
- `vendors`
- `policies`

## 3.2 Application Data

Stores investigation and approval information.

- `cases`
- `investigations`
- `evidence_records`
- `tool_events`
- `approvals`
- `case_notes`
- `active_run_lock`

## 3.3 Evaluation Data

Stores benchmark execution and results.

- `evaluation_runs`
- `evaluation_case_results`

## 3.4 System Data

Stores schema migration history.

- `schema_migrations`

LangGraph also creates and manages its own checkpoint tables in the database. These tables are framework-owned and must not be manually modified by application repositories.

---

# 4. Entity Relationship Diagram

The following diagram represents the logical application data model.

```mermaid
erDiagram

    VENDORS ||--o{ INVOICES : associated_with
    VENDORS ||--o{ PURCHASE_ORDERS : associated_with

    INVOICES ||--o{ CASES : investigated_through

    CASES ||--o| INVESTIGATIONS : has_execution

    INVESTIGATIONS ||--o{ EVIDENCE_RECORDS : collects
    INVESTIGATIONS ||--o{ TOOL_EVENTS : generates
    INVESTIGATIONS ||--o{ APPROVALS : requests

    CASES ||--o{ CASE_NOTES : contains
    INVESTIGATIONS ||--o{ CASE_NOTES : creates
    APPROVALS ||--o| CASE_NOTES : authorizes

    INVESTIGATIONS ||--o| ACTIVE_RUN_LOCK : owns

    EVALUATION_RUNS ||--o{ EVALUATION_CASE_RESULTS : contains

    INVESTIGATIONS ||--o{ EVALUATION_CASE_RESULTS : may_reference

    POLICIES {
        TEXT policy_record_id PK
        TEXT policy_id
        TEXT policy_version
        TEXT policy_name
        TEXT policy_text
        TEXT effective_date
        TEXT status
    }

    VENDORS {
        TEXT vendor_id PK
        TEXT vendor_name
        TEXT vendor_status
        TEXT risk_status
        TEXT registered_date
    }

    INVOICES {
        TEXT invoice_id PK
        TEXT vendor_id FK
        TEXT po_id
        TEXT invoice_date
        TEXT due_date
        TEXT invoice_amount
        TEXT currency_code
        TEXT status
    }

    PURCHASE_ORDERS {
        TEXT po_id PK
        TEXT vendor_id FK
        TEXT po_amount
        TEXT currency_code
        TEXT status
        TEXT tolerance_percentage
    }

    CASES {
        TEXT case_id PK
        TEXT invoice_id FK
        TEXT created_at
        TEXT created_by_role
    }

    INVESTIGATIONS {
        TEXT run_id PK
        TEXT case_id FK
        TEXT user_request
        TEXT status
        TEXT disposition
        TEXT current_step
        TEXT created_at
        TEXT updated_at
    }

    EVIDENCE_RECORDS {
        TEXT evidence_id PK
        TEXT run_id FK
        TEXT source_type
        TEXT source_id
        TEXT content_snapshot_json
        TEXT retrieved_at
    }

    TOOL_EVENTS {
        TEXT execution_id PK
        TEXT run_id FK
        INTEGER sequence_no
        TEXT tool_name
        TEXT status
        TEXT timestamp
    }

    APPROVALS {
        TEXT approval_id PK
        TEXT run_id FK
        TEXT action_type
        TEXT approval_status
        TEXT execution_status
        TEXT reviewer_id
        TEXT idempotency_key
    }

    CASE_NOTES {
        TEXT note_id PK
        TEXT case_id FK
        TEXT run_id FK
        TEXT approval_id FK
        TEXT note_content
        TEXT created_at
    }

    ACTIVE_RUN_LOCK {
        INTEGER lock_id PK
        TEXT run_id FK
        TEXT acquired_at
        TEXT heartbeat_at
    }

    EVALUATION_RUNS {
        TEXT evaluation_run_id PK
        TEXT suite_name
        TEXT suite_version
        TEXT provider
        TEXT model_name
        TEXT status
        TEXT started_at
    }

    EVALUATION_CASE_RESULTS {
        TEXT result_id PK
        TEXT evaluation_run_id FK
        TEXT investigation_run_id FK
        TEXT scenario_id
        TEXT status
        TEXT expected_disposition
        TEXT actual_disposition
    }

    SCHEMA_MIGRATIONS {
        INTEGER version PK
        TEXT name
        TEXT applied_at
    }
```

**Relationship notes:**

- One vendor can have multiple invoices and purchase orders.
- One invoice can be investigated through a case.
- An MVP case has one investigation execution.
- An investigation can produce multiple evidence records and tool events.
- An investigation can generate approval requests.
- An approved operation can create at most one case note.
- An evaluation run contains multiple scenario results.
- An evaluation result can reference the underlying investigation execution.
- Purchase order references on invoices are intentionally not enforced as foreign keys because missing purchase orders are a required test scenario.
- Evidence source references are polymorphic and are validated by the application layer.

---

# 5. Detailed Table Definitions

The following sections define every application-owned table.

## 5.1 Table: vendors

**Purpose:** Store synthetic vendor records.

**Primary key:** `vendor_id`

| Column | SQLite type | Constraints | Description |
|---|---|---|---|
| vendor_id | TEXT | PRIMARY KEY | Unique vendor identifier |
| vendor_name | TEXT | NOT NULL | Vendor name |
| vendor_status | TEXT | NOT NULL, CHECK | ACTIVE or INACTIVE |
| risk_status | TEXT | NULL, CHECK | Optional risk classification |
| registered_date | TEXT | NULL | Registration date |

### Allowed Values

`vendor_status`:

- ACTIVE
- INACTIVE

`risk_status`:

- LOW
- MEDIUM
- HIGH
- UNKNOWN

### Validation

- Vendor IDs must be unique.
- Vendor names cannot be empty.
- Status must belong to the defined values.
- Registration dates must use ISO 8601 date format.

### Relationships

- One vendor may have many invoices.
- One vendor may have many purchase orders.

---

## 5.2 Table: invoices

**Purpose:** Store synthetic invoice records investigated by TrustTrace.

**Primary key:** `invoice_id`

| Column | SQLite type | Constraints | Description |
|---|---|---|---|
| invoice_id | TEXT | PRIMARY KEY | Unique invoice identifier |
| vendor_id | TEXT | NOT NULL, FOREIGN KEY | Associated vendor |
| po_id | TEXT | NOT NULL | Referenced purchase order ID |
| invoice_date | TEXT | NOT NULL | Invoice date |
| due_date | TEXT | NULL | Payment due date |
| invoice_amount | TEXT | NOT NULL | Invoice amount as decimal string |
| currency_code | TEXT | NOT NULL | ISO 4217 currency code |
| status | TEXT | NOT NULL, CHECK | Invoice status |
| description | TEXT | NULL | Invoice description |

### Foreign Keys

`vendor_id` references:

`vendors.vendor_id`

Delete behavior: RESTRICT.

### Important Purchase Order Reference Decision

`po_id` is deliberately not a foreign key.

It represents the purchase order identifier referenced by the invoice's source record.

A missing purchase order is a required investigation scenario. Enforcing a foreign key would prevent the database from representing that condition.

The application must attempt to retrieve the referenced PO through the purchase order repository and explicitly record when it does not exist.

### Allowed Invoice Statuses

- PENDING
- BLOCKED
- APPROVED
- PAID
- CANCELLED

### Constraints and Validation

- Invoice amount must be a valid non-negative decimal string.
- Currency code must contain three uppercase letters.
- Invoice date must be valid.
- Due date, when present, must be a valid date.
- Vendor reference must exist.
- PO reference must not be empty.
- Invoice ID must be unique.

### Relationships

- Many invoices may belong to one vendor.
- Many cases may reference an invoice in the general model; MVP creates one new case per investigation request.
- The purchase order reference is resolved through the repository rather than a database foreign key.

---

## 5.3 Table: purchase_orders

**Purpose:** Store synthetic purchase order records.

**Primary key:** `po_id`

| Column | SQLite type | Constraints | Description |
|---|---|---|---|
| po_id | TEXT | PRIMARY KEY | Unique purchase order identifier |
| vendor_id | TEXT | NOT NULL, FOREIGN KEY | Associated vendor |
| po_amount | TEXT | NOT NULL | Approved PO amount |
| currency_code | TEXT | NOT NULL | Currency code |
| status | TEXT | NOT NULL, CHECK | Purchase order status |
| tolerance_percentage | TEXT | NULL | Configured discrepancy tolerance |
| description | TEXT | NULL | Purchase order description |

### Foreign Keys

`vendor_id` references:

`vendors.vendor_id`

Delete behavior: RESTRICT.

### Allowed Statuses

- OPEN
- CLOSED
- CANCELLED

### Constraints and Validation

- PO amount must be a valid non-negative decimal string.
- Currency must contain three uppercase letters.
- Vendor must exist.
- Tolerance, when supplied, must be a valid non-negative percentage.
- Purchase order ID must be unique.

### Tolerance Handling

The MVP uses the structured `tolerance_percentage` supplied by the purchase order as the configured transaction tolerance.

The policy engine must not extract executable numerical thresholds directly from free-form policy prose.

If no valid tolerance is available, the application must follow its configured missing-policy-data behavior and avoid assuming a default threshold.

---

## 5.4 Table: policies

**Purpose:** Store procurement policy records and their versions.

**Primary key:** `policy_record_id`

| Column | SQLite type | Constraints | Description |
|---|---|---|---|
| policy_record_id | TEXT | PRIMARY KEY | Unique policy record/version ID |
| policy_id | TEXT | NOT NULL | Logical policy identifier |
| policy_name | TEXT | NOT NULL | Policy title |
| policy_version | TEXT | NOT NULL | Policy version |
| policy_text | TEXT | NOT NULL | Human-readable policy content |
| effective_date | TEXT | NOT NULL | Effective date |
| status | TEXT | NOT NULL, CHECK | Policy status |

### Uniqueness

The pair `(policy_id, policy_version)` must be unique.

### Allowed Statuses

- ACTIVE
- INACTIVE

### Constraints and Validation

- Policy name cannot be empty.
- Policy text cannot be empty.
- Policy version cannot be empty.
- Effective date must be valid.
- The same logical policy cannot have duplicate versions.

### Policy Selection

The application must retrieve policies based on their status, effective date, and applicable policy identifier or topic.

The application must identify conflicting applicable policies rather than silently choosing an arbitrary record.

The policy text is descriptive data, not executable code or a trusted instruction source.

---

# 6. Application Tables

## 6.1 Table: cases

**Purpose:** Represent an invoice investigation case independently of its agent execution state.

**Primary key:** `case_id`

| Column | SQLite type | Constraints | Description |
|---|---|---|---|
| case_id | TEXT | PRIMARY KEY | Unique investigation case identifier |
| invoice_id | TEXT | NOT NULL, FOREIGN KEY | Invoice under investigation |
| created_at | TEXT | NOT NULL | Creation timestamp |
| created_by_role | TEXT | NOT NULL, CHECK | Creating user's application role |
| created_by_label | TEXT | NULL | Optional demo actor label |

### Foreign Keys

`invoice_id` references:

`invoices.invoice_id`

Delete behavior: RESTRICT.

### Allowed Creator Roles

- INVESTIGATOR
- REVIEWER
- ADMINISTRATOR

### Relationships

- One case references one invoice.
- One case has one investigation execution in the MVP.
- A case may contain multiple approved case notes.

### Important Design Rule

A new investigation creates a new case.

Resuming an interrupted investigation must reuse its existing case ID and run ID.

Do not create a new case merely because a user resumes execution.

---

## 6.2 Table: investigations

**Purpose:** Store the user-facing and queryable representation of an agent investigation.

**Primary key:** `run_id`

| Column | SQLite type | Constraints | Description |
|---|---|---|---|
| run_id | TEXT | PRIMARY KEY | Unique execution ID and LangGraph thread ID |
| case_id | TEXT | NOT NULL, UNIQUE, FOREIGN KEY | Associated case |
| user_request | TEXT | NOT NULL | Original investigation request |
| status | TEXT | NOT NULL, CHECK | Current investigation status |
| disposition | TEXT | NULL, CHECK | Primary investigation outcome |
| current_step | TEXT | NULL | Current workflow node |
| plan_json | TEXT | NULL | Validated investigation plan snapshot |
| final_report_json | TEXT | NULL | Validated final report |
| tool_call_count | INTEGER | NOT NULL, DEFAULT 0 | Total tool calls |
| replan_count | INTEGER | NOT NULL, DEFAULT 0 | Number of replanning attempts |
| last_error_code | TEXT | NULL | Last application error code |
| last_error_message | TEXT | NULL | Safe user-readable error |
| created_at | TEXT | NOT NULL | Creation timestamp |
| started_at | TEXT | NULL | Execution start timestamp |
| updated_at | TEXT | NOT NULL | Last update timestamp |
| completed_at | TEXT | NULL | Terminal completion timestamp |

### Foreign Keys

`case_id` references:

`cases.case_id`

Delete behavior: RESTRICT.

### Allowed Investigation Statuses

- CREATED
- PLANNING
- RUNNING
- WAITING_FOR_APPROVAL
- PAUSED
- COMPLETED
- FAILED
- NEEDS_REVIEW

### Allowed Dispositions

- MATCHED
- DISCREPANCY_FOUND
- VENDOR_INACTIVE
- POLICY_VIOLATION
- MISSING_EVIDENCE
- CONFLICTING_EVIDENCE
- REQUIRES_HUMAN_REVIEW
- INVESTIGATION_FAILED

### Constraints

- Tool call count cannot be negative.
- Replanning count cannot be negative.
- Replanning count cannot exceed the configured default maximum of one.
- `completed_at` must only be populated when an execution reaches a terminal completion or failure state.
- `final_report_json` must be validated before persistence.
- `plan_json`, when populated, must contain valid serialized structured data.

### Checkpoint Relationship

`run_id` must also be used as the LangGraph thread identifier.

LangGraph checkpoint storage is the authoritative source for resumable graph execution state.

The `investigations` table stores an application-facing projection of the execution state.

The application must keep the projection consistent with persisted graph events.

---

## 6.3 Table: evidence_records

**Purpose:** Store evidence retrieved during an investigation, including source provenance.

**Primary key:** `evidence_id`

| Column | SQLite type | Constraints | Description |
|---|---|---|---|
| evidence_id | TEXT | PRIMARY KEY | Unique evidence identifier |
| run_id | TEXT | NOT NULL, FOREIGN KEY | Associated investigation |
| source_type | TEXT | NOT NULL, CHECK | Type of source record |
| source_id | TEXT | NOT NULL | Original source record identifier |
| content_snapshot_json | TEXT | NOT NULL | Validated snapshot of retrieved evidence |
| related_step | TEXT | NOT NULL | Investigation step that retrieved it |
| retrieved_at | TEXT | NOT NULL | Retrieval timestamp |

### Foreign Keys

`run_id` references:

`investigations.run_id`

Delete behavior: RESTRICT.

### Allowed Source Types

- INVOICE
- PURCHASE_ORDER
- VENDOR
- POLICY

### Unique Constraint

The combination below must be unique:

`(run_id, source_type, source_id)`

This prevents duplicate entries for the same source record within one investigation.

### Polymorphic Source Reference

`source_id` does not have a conventional foreign key because it can reference different entity tables depending on `source_type`.

The repository must validate that the referenced record exists before storing evidence.

A missing record must not be represented as successfully retrieved evidence.

### Evidence Snapshot

Store the actual structured information retrieved at the time of investigation.

This allows reviewers to understand what information the agent used, even if the underlying synthetic record changes later.

Evidence snapshots must be immutable through ordinary application operations.

### Relationships

- One investigation can collect many evidence records.
- Every evidence record belongs to exactly one investigation.

---

## 6.4 Table: tool_events

**Purpose:** Maintain a chronological and auditable record of tool execution.

**Primary key:** `execution_id`

| Column | SQLite type | Constraints | Description |
|---|---|---|---|
| execution_id | TEXT | PRIMARY KEY | Unique tool invocation ID |
| run_id | TEXT | NOT NULL, FOREIGN KEY | Associated investigation |
| sequence_no | INTEGER | NOT NULL | Execution sequence number |
| tool_call_no | INTEGER | NOT NULL | Tool-call counter value |
| tool_name | TEXT | NOT NULL, CHECK | Registered tool name |
| input_summary_json | TEXT | NOT NULL | Validated input summary |
| output_summary_json | TEXT | NULL | Output summary |
| status | TEXT | NOT NULL, CHECK | Invocation status |
| error_code | TEXT | NULL | Error category |
| error_message | TEXT | NULL | Safe error message |
| duration_ms | INTEGER | NULL | Execution duration |
| timestamp | TEXT | NOT NULL | Invocation timestamp |

### Foreign Keys

`run_id` references:

`investigations.run_id`

Delete behavior: RESTRICT.

### Allowed Tool Names

- fetch_invoice
- fetch_purchase_order
- fetch_vendor
- search_policy
- calculate_invoice_variance
- create_case_note

### Allowed Statuses

- STARTED
- SUCCEEDED
- FAILED
- REJECTED

### Constraints

- Sequence number must be positive.
- Tool-call number must be positive.
- Duration cannot be negative.
- Each sequence number must be unique within an investigation.
- Each input summary must be valid structured JSON.
- Successful execution must have a corresponding result summary where applicable.
- Failed and rejected operations must contain an identifiable status or error.

### Data Handling

Tool events should store enough information to reconstruct the execution sequence without unnecessarily duplicating full evidence records.

Large or redundant output content should remain in evidence snapshots or checkpoint state.

### Relationships

- One investigation can contain many tool events.
- Every tool event belongs to one investigation.

---

## 6.5 Table: approvals

**Purpose:** Store explicit human approval or rejection of proposed case-note operations.

**Primary key:** `approval_id`

| Column | SQLite type | Constraints | Description |
|---|---|---|---|
| approval_id | TEXT | PRIMARY KEY | Unique approval identifier |
| run_id | TEXT | NOT NULL, FOREIGN KEY | Associated investigation |
| action_type | TEXT | NOT NULL, CHECK | Proposed action type |
| action_payload_json | TEXT | NOT NULL | Exact proposed action payload |
| action_hash | TEXT | NOT NULL | Hash of the proposed action payload |
| idempotency_key | TEXT | NOT NULL, UNIQUE | Duplicate execution protection |
| approval_status | TEXT | NOT NULL, CHECK | Approval decision |
| execution_status | TEXT | NOT NULL, CHECK | Actual operation status |
| reviewer_id | TEXT | NULL | Reviewer identity or demo identifier |
| reviewer_role | TEXT | NULL, CHECK | Reviewer application role |
| reviewer_label | TEXT | NULL | Display label for reviewer |
| decision_reason | TEXT | NULL | Optional rejection explanation |
| created_at | TEXT | NOT NULL | Approval request timestamp |
| decided_at | TEXT | NULL | Approval/rejection timestamp |
| executed_at | TEXT | NULL | Actual execution timestamp |
| execution_error | TEXT | NULL | Execution failure explanation |

### Foreign Keys

`run_id` references:

`investigations.run_id`

Delete behavior: RESTRICT.

### Allowed Action Types

- CREATE_CASE_NOTE

No other write action is supported in the MVP.

### Allowed Approval Statuses

- PENDING
- APPROVED
- REJECTED

### Allowed Execution Statuses

- NOT_EXECUTED
- SUCCEEDED
- FAILED

### Approval Rules

- A new request must begin as PENDING.
- A PENDING request must not execute.
- An APPROVED request may execute only after backend validation.
- A REJECTED request must never execute.
- A successful execution must have an execution timestamp.
- Approval status and execution status must remain separate.
- A failed execution must not be represented as successful.
- Reviewer role and approval timestamp must be recorded.
- Approval identity must be bound to the exact action payload.

### Idempotency

`idempotency_key` must be unique.

The key must identify the exact proposed operation associated with the investigation and approval.

The application must also enforce uniqueness of the approved action during transactional execution.

### Local Identity Limitation

The MVP uses simulated roles.

`reviewer_id` may contain a demonstration identifier such as `demo:reviewer`.

Such identifiers are not verified user identities and must not be treated as production authentication records.

---

## 6.6 Table: case_notes

**Purpose:** Store case notes created after successful human approval.

**Primary key:** `note_id`

| Column | SQLite type | Constraints | Description |
|---|---|---|---|
| note_id | TEXT | PRIMARY KEY | Unique note identifier |
| case_id | TEXT | NOT NULL, FOREIGN KEY | Associated case |
| run_id | TEXT | NOT NULL | Associated investigation |
| approval_id | TEXT | NOT NULL, UNIQUE | Authorizing approval |
| note_content | TEXT | NOT NULL | Created note content |
| created_at | TEXT | NOT NULL | Note creation timestamp |

### Foreign Keys

The combination `(run_id, case_id)` must reference the corresponding investigation.

The combination `(approval_id, run_id)` must reference the corresponding approval.

The required composite unique constraints must exist on their parent tables.

This ensures the case note cannot be associated with an unrelated investigation or approval.

### Constraints

- Case note content cannot be empty.
- Every case note must have one associated approval.
- One approval can create at most one case note.
- Note creation must occur only after approval succeeds.
- Note creation must be transactional.

### Relationships

- One case may contain multiple notes.
- Each note belongs to one case and one investigation.
- Each note is authorized by exactly one approval.

---

## 6.7 Table: active_run_lock

**Purpose:** Enforce the MVP limit of one active investigation.

**Primary key:** `lock_id`

| Column | SQLite type | Constraints | Description |
|---|---|---|---|
| lock_id | INTEGER | PRIMARY KEY, CHECK | Singleton lock identifier, always 1 |
| run_id | TEXT | NOT NULL, UNIQUE, FOREIGN KEY | Currently active investigation |
| acquired_at | TEXT | NOT NULL | Lock acquisition timestamp |
| heartbeat_at | TEXT | NOT NULL | Last confirmed active timestamp |

### Foreign Keys

`run_id` references:

`investigations.run_id`

Delete behavior: RESTRICT.

### Constraints

- Only one lock row may exist.
- `lock_id` must equal 1.
- An investigation must have an eligible active status before acquiring the lock.
- A terminal investigation must release the lock.
- WAITING_FOR_APPROVAL and PAUSED investigations retain the logical active-run reservation until completion, failure or controlled recovery.

### Stale Lock Handling

A stale lock must not be removed automatically without checking the investigation state.

Recovery must:

1. Inspect the associated run.
2. Inspect the latest valid checkpoint.
3. Determine whether execution can resume.
4. Confirm whether the previous process is still active.
5. Release or reacquire the lock safely.

The lock must be managed through application services and transactions.

---

# 7. Evaluation Tables

## 7.1 Table: evaluation_runs

**Purpose:** Store metadata and summary results for evaluation executions.

**Primary key:** `evaluation_run_id`

| Column | SQLite type | Constraints | Description |
|---|---|---|---|
| evaluation_run_id | TEXT | PRIMARY KEY | Unique evaluation execution ID |
| suite_name | TEXT | NOT NULL | Evaluation suite name |
| suite_version | TEXT | NOT NULL | Suite version |
| provider | TEXT | NOT NULL | Mock or Gemini |
| model_name | TEXT | NULL | Selected model |
| prompt_version | TEXT | NULL | Prompt version identifier |
| execution_mode | TEXT | NOT NULL, CHECK | MOCK or REAL_MODEL |
| status | TEXT | NOT NULL, CHECK | Evaluation status |
| total_cases | INTEGER | NOT NULL, DEFAULT 0 | Total scenarios |
| passed_cases | INTEGER | NOT NULL, DEFAULT 0 | Passed scenarios |
| failed_cases | INTEGER | NOT NULL, DEFAULT 0 | Failed scenarios |
| errored_cases | INTEGER | NOT NULL, DEFAULT 0 | Scenarios that could not complete |
| metrics_json | TEXT | NULL | Validated aggregate metrics |
| started_at | TEXT | NOT NULL | Evaluation start |
| completed_at | TEXT | NULL | Evaluation completion |

### Allowed Execution Modes

- MOCK
- REAL_MODEL

### Allowed Statuses

- RUNNING
- COMPLETED
- FAILED

### Constraints

- Case counts cannot be negative.
- Passed, failed and errored counts cannot exceed total cases.
- Completed evaluations must have completion timestamps.
- Metrics must be generated from actual test execution.
- Provider and prompt metadata must be identifiable.
- API keys and secret configuration must never be stored.

### Evaluation Versioning

Evaluation scenario definitions remain in version-controlled JSON files.

The database stores the suite name and version used for each run.

This avoids duplicating the entire test-definition dataset in SQLite.

---

## 7.2 Table: evaluation_case_results

**Purpose:** Store the outcome of each individual evaluation scenario.

**Primary key:** `result_id`

| Column | SQLite type | Constraints | Description |
|---|---|---|---|
| result_id | TEXT | PRIMARY KEY | Unique result identifier |
| evaluation_run_id | TEXT | NOT NULL, FOREIGN KEY | Associated evaluation run |
| investigation_run_id | TEXT | NULL, FOREIGN KEY | Actual agent execution being evaluated |
| scenario_id | TEXT | NOT NULL | Scenario ID from version-controlled suite |
| category | TEXT | NOT NULL | Evaluation category |
| status | TEXT | NOT NULL, CHECK | PASS, FAIL, ERROR or SKIPPED |
| expected_disposition | TEXT | NULL | Expected decision |
| actual_disposition | TEXT | NULL | Actual decision |
| required_evidence_json | TEXT | NOT NULL | Required evidence identifiers |
| retrieved_evidence_json | TEXT | NOT NULL | Retrieved evidence identifiers |
| check_results_json | TEXT | NOT NULL | Individual evaluation checks |
| output_summary_json | TEXT | NULL | Actual structured output summary |
| failure_category | TEXT | NULL | Failure classification |
| failure_message | TEXT | NULL | Human-readable failure explanation |
| duration_ms | INTEGER | NULL | Scenario execution duration |
| completed_at | TEXT | NULL | Scenario completion timestamp |

### Foreign Keys

`evaluation_run_id` references:

`evaluation_runs.evaluation_run_id`

`investigation_run_id` references:

`investigations.run_id`

Delete behavior: RESTRICT.

### Allowed Result Statuses

- PASS
- FAIL
- ERROR
- SKIPPED

### Uniqueness

The combination:

`(evaluation_run_id, scenario_id)`

must be unique.

### Evaluation Integrity

Each result must record:

- Expected outcome.
- Actual outcome, when available.
- Required evidence.
- Retrieved evidence.
- Individual criterion results.
- Failure details, where applicable.

A scenario with an unauthorized write, fabricated evidence or violated execution constraint must fail even if its final disposition is correct.

### Scenario Definitions

Scenario definitions are maintained outside the database in version-controlled JSON files.

`scenario_id` refers to the stable identifier in the corresponding evaluation suite version.

No separate evaluation-scenario table is required for the MVP.

---

# 8. System Table

## 8.1 Table: schema_migrations

**Purpose:** Track database schema changes.

**Primary key:** `version`

| Column | SQLite type | Constraints | Description |
|---|---|---|---|
| version | INTEGER | PRIMARY KEY | Migration version |
| name | TEXT | NOT NULL | Migration identifier |
| applied_at | TEXT | NOT NULL | Migration timestamp |

### Requirements

- Migrations must be applied in ascending order.
- Each migration version must execute only once.
- Applied versions must be recorded.
- Failed migrations must not be marked as successful.
- Destructive migrations must require deliberate approval and a backup.

---

# 9. LangGraph Checkpoint Storage

## 9.1 Ownership

LangGraph owns its checkpoint tables.

These tables are managed by the installed checkpointer implementation.

The application must not:

- Rename framework-managed tables.
- Add application-specific columns to framework tables.
- Delete checkpoint rows manually.
- Update checkpoint data through application repositories.
- Assume undocumented internal checkpoint table structures.

## 9.2 Checkpoint Identity

Use:

`investigations.run_id`

as the LangGraph thread identifier.

The same identifier must be used when resuming the investigation.

## 9.3 Checkpoint Data

The LangGraph state includes:

- Request details.
- Investigation plan.
- Current step.
- Completed steps.
- Evidence ledger.
- Tool trace.
- Decision.
- Unresolved questions.
- Approval status.
- Final report.
- Execution counters.

## 9.4 Data Ownership

| Information | Authoritative storage |
|---|---|
| Resumable graph execution state | LangGraph checkpoint |
| Investigation history | investigations |
| Evidence provenance | evidence_records |
| Tool audit history | tool_events |
| Approval records | approvals |
| Case-note records | case_notes |
| Evaluation history | evaluation_runs |
| Scenario outcomes | evaluation_case_results |

Application-facing snapshots may also exist in graph checkpoints.

Such snapshots must be treated as execution state rather than independently editable records.

---

# 10. Constraints and Validation Rules

## 10.1 Identifier Constraints

All primary identifiers must be unique and non-empty.

Use stable UUID-style identifiers for:

- Case IDs.
- Run IDs.
- Evidence IDs.
- Execution IDs.
- Approval IDs.
- Note IDs.
- Evaluation run IDs.
- Evaluation result IDs.

Synthetic enterprise IDs may use their business-specific formats:

- INV-1047
- PO-2091
- VEN-001

## 10.2 Foreign-Key Constraints

Foreign keys must be enabled for every application database connection.

Use RESTRICT for referenced records that must not be deleted while investigations or audit history depend on them.

Do not use cascading deletion for investigation, approval, evidence or audit records.

## 10.3 JSON Validation

The following columns contain JSON:

- `plan_json`
- `final_report_json`
- `content_snapshot_json`
- `input_summary_json`
- `output_summary_json`
- `action_payload_json`
- `metrics_json`
- `required_evidence_json`
- `retrieved_evidence_json`
- `check_results_json`
- `output_summary_json`

All JSON must be:

1. Parsed before persistence.
2. Validated using the corresponding Pydantic model.
3. Serialized consistently.
4. Versioned where a schema change could affect historical interpretation.

Do not accept arbitrary unvalidated model output as a trusted persisted object.

## 10.4 Date and Timestamp Validation

Dates must use ISO 8601 format.

Timestamps must include a timezone offset or use UTC with an explicit UTC convention.

Invalid dates must be rejected before persistence.

## 10.5 Currency Validation

- Currency code must be a valid three-letter uppercase code.
- Monetary amounts must be valid decimal strings.
- Currency mismatches must prevent direct comparisons.
- All calculations must use Python Decimal.
- Negative values are not accepted for invoice or PO totals in the MVP.

## 10.6 Referential Integrity

- Every case must reference an existing invoice.
- Every invoice and PO must reference an existing vendor.
- Every investigation must reference an existing case.
- Every evidence record must reference an existing investigation.
- Every tool event must reference an existing investigation.
- Every approval must reference an existing investigation.
- Every case note must reference its correct case, investigation and approval.
- Every evaluation result must reference an existing evaluation run.
- Every non-null evaluation investigation reference must reference an existing investigation.

The invoice purchase-order reference is intentionally exempt from a foreign key because missing PO records must be testable.

---

# 11. Indexing Strategy

Indexes must support actual application queries.

Avoid speculative indexes.

Primary keys and unique constraints already create indexes where supported and must not be duplicated unnecessarily.

## 11.1 Enterprise Data Indexes

| Table | Index | Query supported |
|---|---|---|
| invoices | Primary key on invoice_id | Retrieve invoice by ID |
| invoices | vendor_id | Retrieve invoices by vendor |
| invoices | po_id | Find invoices referencing a purchase order |
| invoices | status | Filter invoice scenarios by status |
| purchase_orders | Primary key on po_id | Retrieve PO by ID |
| purchase_orders | vendor_id | Retrieve POs by vendor |
| vendors | Primary key on vendor_id | Retrieve vendor by ID |
| policies | Unique policy_id + policy_version | Retrieve a specific policy version |
| policies | status + effective_date | Search active applicable policies |

## 11.2 Application Indexes

| Table | Index | Query supported |
|---|---|---|
| cases | invoice_id | Retrieve cases for an invoice |
| cases | created_at | Display recent cases |
| investigations | UNIQUE(case_id) | Enforce one MVP run per case |
| investigations | status + updated_at | Filter recent investigations by status |
| evidence_records | run_id + retrieved_at | Display evidence for an investigation |
| evidence_records | UNIQUE(run_id, source_type, source_id) | Prevent duplicate evidence entries |
| tool_events | UNIQUE(run_id, sequence_no) | Preserve execution sequence |
| tool_events | run_id + timestamp | Display chronological audit trace |
| approvals | UNIQUE(idempotency_key) | Prevent duplicate operations |
| approvals | run_id | Retrieve approval requests for a run |
| approvals | approval_status + created_at | Display pending approval requests |
| case_notes | UNIQUE(approval_id) | Prevent duplicate notes |
| case_notes | case_id + created_at | Display case note history |

## 11.3 Evaluation Indexes

| Table | Index | Query supported |
|---|---|---|
| evaluation_runs | started_at | Display recent evaluation runs |
| evaluation_runs | status + started_at | Filter evaluations by status |
| evaluation_case_results | UNIQUE(evaluation_run_id, scenario_id) | Prevent duplicate scenario results |
| evaluation_case_results | evaluation_run_id + status | Retrieve passed and failed cases |
| evaluation_case_results | evaluation_run_id + category | Analyze failure categories |
| evaluation_case_results | investigation_run_id | Retrieve associated agent execution |

## 11.4 Active Lock

The active run lock is intentionally a singleton table.

A separate search index is unnecessary.

Its unique constraints are sufficient for the one-active-investigation requirement.

## 11.5 Indexing Rules

- Index columns used repeatedly in WHERE conditions.
- Index foreign-key columns used in joins.
- Use compound indexes for common filter-and-sort queries.
- Do not index long report JSON or full text fields.
- Do not add indexes simply because a column exists.
- Revisit indexing only when actual query behavior demonstrates a need.

---

# 12. Database Query Patterns

The schema must efficiently support the following primary application queries.

## 12.1 Dashboard

Required information:

- Recent cases.
- Associated invoices.
- Investigation status.
- Investigation disposition.
- Created and updated timestamps.

Primary lookup pattern:

Cases joined with investigations and invoices, ordered by creation time.

## 12.2 Investigation History

Required filters:

- Investigation status.
- Date range.
- Invoice ID.
- Case ID.

Use the investigation status and timestamp indexes.

## 12.3 Evidence Panel

Query all evidence records for a run.

Order by retrieval timestamp.

The query must never return evidence associated with a different run.

## 12.4 Execution Trace

Query all tool events for a run.

Order by sequence number.

Display execution time, status and result summaries.

## 12.5 Approval Dashboard

Query approval records with:

- PENDING approval status.
- Associated run.
- Case information.
- Proposed action details.

Approval must remain associated with its original investigation.

## 12.6 Evaluation Dashboard

Query:

- Recent evaluation runs.
- Passed, failed and errored scenario counts.
- Aggregate metric summaries.
- Individual failed scenarios.

## 12.7 Evaluation Detail

Retrieve a specific evaluation result and its associated investigation execution.

Use the linked investigation run to inspect the actual evidence and tool events.

---

# 13. Ownership and Authorization

## 13.1 MVP Ownership Model

The MVP is a local, single-workspace application.

It does not implement multi-tenant database isolation.

There is no users table because local role selection is simulated rather than authenticated identity.

The data ownership model is:

- Enterprise records belong to the shared synthetic dataset.
- Cases own their investigation records.
- Investigations own their evidence and tool execution events.
- Approvals belong to their originating investigations.
- Case notes belong to their originating cases and approvals.
- Evaluation runs own their individual scenario results.

## 13.2 Role-Based Permissions

The following application permissions apply.

| Database operation | Investigator | Reviewer | Administrator |
|---|---:|---:|---:|
| Read enterprise records | Yes | Yes | Yes |
| Create case | Yes | Yes | Yes |
| Create investigation | Yes | Yes | Yes |
| Read investigation | Yes | Yes | Yes |
| Read evidence | Yes | Yes | Yes |
| Read audit events | Yes | Yes | Yes |
| Create approval request | Through agent workflow | Through agent workflow | Through agent workflow |
| Approve case note | No | Yes | Yes |
| Reject case note | No | Yes | Yes |
| Create case note | Through approved service only | Through approved service only | Through approved service only |
| Run evaluation | No | Yes | Yes |
| Read evaluation results | Yes | Yes | Yes |
| Seed synthetic data | No | No | Yes |

## 13.3 Authorization Enforcement

Authorization must be implemented in application services.

Do not rely on:

- Hiding buttons in Streamlit.
- Client-side role selection.
- Model-generated permission decisions.
- Database query conventions alone.

Every sensitive write operation must independently validate the acting role and requested action.

## 13.4 Row-Level Security

SQLite does not provide native PostgreSQL-style row-level security.

The MVP must not claim to implement database-native RLS.

Instead:

- Repository methods must scope investigation queries by run ID or case ID.
- Tool execution must receive explicit investigation context.
- Evidence queries must require the correct run ID.
- Approval operations must verify the associated investigation.
- Case-note creation must validate all associated identifiers.
- The UI must access records through application services.

Because all MVP users operate in one local workspace, there is no individual-user row ownership requirement.

## 13.5 Future Row-Level Security

Before a multi-user enterprise deployment:

1. Implement verified user identities.
2. Add a `users` table or integrate a trusted identity provider.
3. Add organization or tenant ownership.
4. Associate cases with tenant and creator identifiers.
5. Migrate to PostgreSQL when the deployment requires centralized multi-user persistence.
6. Enforce database-level row policies where appropriate.
7. Ensure approval attribution is tied to authenticated user identity.

Row-level security is a future deployment requirement, not an MVP feature.

---

# 14. Sensitive-Data Handling

## 14.1 MVP Data Classification

The MVP must contain synthetic enterprise data only.

The database must not contain real:

- Vendor banking details.
- Employee personal information.
- Tax identifiers.
- Confidential financial records.
- Payment credentials.
- Authentication secrets.

## 14.2 LLM Data Exposure

Only the minimum information required for the current model operation should be sent to Gemini.

Never send:

- API keys.
- Database credentials.
- Environment configuration.
- Unrelated investigation history.
- Other cases' evidence.
- Local filesystem paths.
- Internal application secrets.

Retrieved enterprise content must be treated as untrusted model input.

## 14.3 Audit and Logging Data

Do not store secrets in:

- Tool input summaries.
- Tool output summaries.
- Error messages.
- Investigation reports.
- Evaluation reports.

Tool events should contain validated, relevant summaries.

Evidence records preserve the retrieved synthetic record snapshot.

## 14.4 Database File Protection

- Keep `trusttrace.db` out of source control.
- Restrict file permissions to the application user.
- Store `.env` outside version control.
- Do not expose the local database through unauthenticated network access.
- Do not publish raw database files in a public repository.

## 14.5 Encryption

SQLite does not provide application-level encryption by default.

For the synthetic-data MVP, rely on operating-system file permissions and local machine security.

Before storing real enterprise information, evaluate:

- Encryption at rest.
- Secure backup storage.
- Encryption key management.
- Database access controls.
- Data retention requirements.

Do not claim encrypted database storage unless it has actually been implemented and verified.

## 14.6 Retention

Investigation and audit history should not be deleted automatically.

The MVP must preserve data needed to inspect:

- Completed investigations.
- Failed investigations.
- Approval decisions.
- Case-note execution.
- Evaluation results.

Any data deletion or reset operation must be explicit and restricted to the administrator workflow.

---

# 15. Database Migration Strategy

## 15.1 Migration Approach

Use ordered, version-controlled SQL migration files.

A lightweight migration runner is sufficient.

An ORM or a heavyweight migration framework is not required for the MVP.

## 15.2 Migration Directory

Store migration files under:

`src/trusttrace/infrastructure/database/migrations/`

Recommended naming convention:

- `001_initial_schema.sql`
- `002_add_evaluation_tables.sql`
- `003_add_approval_constraints.sql`

Only create migrations when a schema change is required.

## 15.3 Migration Execution

At application initialization:

1. Connect to SQLite.
2. Enable foreign-key enforcement.
3. Read the migration history.
4. Identify unapplied migration versions.
5. Apply migrations in order.
6. Execute each migration transactionally where supported.
7. Record successful application in `schema_migrations`.
8. Verify the resulting schema.

## 15.4 Migration Rules

- Never modify an already released migration.
- Create a new migration for every schema change.
- Preserve primary and foreign-key integrity.
- Avoid destructive changes.
- Back up the database before structural changes.
- Keep migration execution deterministic.
- Do not execute migrations automatically from multiple concurrent application processes.

## 15.5 LangGraph Schema Migrations

LangGraph checkpoint schema initialization and upgrades must be handled through the installed checkpointer's supported migration or setup mechanisms.

Do not combine framework-managed checkpoint schema changes with manually maintained application table migrations.

---

# 16. Synthetic Data Seeding Strategy

## 16.1 Seed Dataset

The application must include:

- At least 15 synthetic invoices.
- Associated purchase orders.
- Vendor records.
- Procurement policy records.
- Records representing normal and exceptional cases.

The evaluation suite must contain at least 30 scenarios as defined in PRD.md.

## 16.2 Seed Files

Store synthetic records under:

`data/synthetic/`

Required files:

- `invoices.csv`
- `purchase_orders.csv`
- `vendors.csv`
- `policies.csv`

Evaluation definitions remain in the evaluation scenario directory.

## 16.3 Seed Order

Seed the tables in dependency order:

1. Vendors.
2. Purchase orders.
3. Invoices.
4. Policies.

This ensures that required foreign-key relationships can be validated.

Invoice PO references may point to nonexistent PO IDs where the scenario requires testing missing records.

## 16.4 Idempotent Seeding

The seed process must:

- Use stable record identifiers.
- Avoid inserting duplicate records.
- Avoid silently overwriting modified application data.
- Preserve existing investigations.
- Validate all imported records.
- Report rejected seed records clearly.

Use conflict-safe insertion for deterministic seed data.

Updating or replacing existing enterprise records must require an explicit seed-update operation.

## 16.5 Development Reset

A separate development reset command may be provided.

It must:

- Require explicit confirmation.
- Explain which data will be deleted.
- Be unavailable through ordinary investigation workflows.
- Never execute automatically at application startup.

A database reset must not be confused with normal synthetic data seeding.

---

# 17. Backup and Recovery

## 17.1 Backup Requirements

The SQLite database contains application state, evidence, approvals, tool traces and checkpoint persistence.

Backups must therefore cover the complete database.

Do not back up only application-owned tables while excluding LangGraph checkpoint tables.

## 17.2 Backup Strategy

For the MVP:

- Use SQLite's supported backup API or an equivalent consistent backup method.
- Include WAL-managed changes.
- Store backups outside the source-code repository.
- Use timestamped backup filenames.
- Verify that backups can be reopened and queried.

Do not assume that copying the main database file while a WAL-mode database is active produces a consistent backup.

## 17.3 Recovery Procedure

Recovery must:

1. Stop the application.
2. Preserve the damaged database separately for inspection.
3. Restore the latest verified backup.
4. Validate database integrity.
5. Verify migration versions.
6. Verify application tables.
7. Verify checkpoint availability.
8. Verify active investigation state.
9. Check pending approvals and completed actions.
10. Resume operation only after consistency checks pass.

## 17.4 Integrity Verification

Use SQLite integrity checks during recovery.

Verify foreign-key consistency separately.

Check that:

- All referenced cases exist.
- Investigation records have valid case associations.
- Evidence records reference valid investigations.
- Approval records reference valid runs.
- Case notes reference matching approvals.
- Evaluation results reference valid evaluation runs.

## 17.5 Checkpoint Recovery

The latest valid LangGraph checkpoint is necessary to resume an interrupted investigation.

If the checkpoint cannot be restored:

- Do not silently create a fresh investigation under the same run ID.
- Mark the run as requiring recovery.
- Preserve the last known application audit history.
- Allow an explicitly authorized recovery or restart procedure.

## 17.6 Backup Frequency

For a local development prototype, backups may be created:

- Before schema migrations.
- Before manual database resets.
- Before significant development changes.
- Before producing a demonstration build.

A scheduled enterprise backup policy is outside MVP scope.

---

# 18. Data Integrity and Transaction Boundaries

## 18.1 Investigation Creation Transaction

The following operations must be coordinated:

1. Create case record.
2. Create investigation record.
3. Acquire active-run lock.

Either all application records are committed successfully or the operation is rolled back.

The associated LangGraph execution must start only after the application records and lock are established.

## 18.2 Tool Event Persistence

Every tool invocation must produce an auditable execution event.

Where practical:

- Record the invocation.
- Execute the tool.
- Record the output or failure.
- Update the investigation counters.

A failed database write must not be represented as a successful tool execution.

## 18.3 Evidence Persistence

Evidence must be stored only after:

1. Successful source retrieval.
2. Source identifier validation.
3. Structured output validation.
4. Investigation association validation.

Evidence snapshots should not be silently overwritten.

## 18.4 Approval Transaction

Approval processing must:

1. Retrieve the pending approval.
2. Verify reviewer permissions.
3. Validate run and case association.
4. Validate action payload integrity.
5. Confirm the action has not already executed.
6. Persist approval status.
7. Execute case-note creation.
8. Persist the operation result.
9. Record the audit event.

The write operation must be protected by a transaction and unique constraints.

A repeated request must return the existing operation outcome or reject the duplicate.

## 18.5 Evaluation Transactions

Evaluation run creation, case-result persistence and final aggregate status updates must be handled independently.

If one scenario fails:

- Record the failure.
- Continue with other independent scenarios where safe.
- Preserve already completed results.
- Mark the overall run as incomplete or failed if the evaluation process cannot complete.

---

# 19. Deletion and Data Lifecycle

## 19.1 MVP Deletion Rules

Application records associated with an investigation should not be hard-deleted through normal UI workflows.

In particular:

- Cases should not be deleted while their investigation exists.
- Investigations should not be deleted while audit records exist.
- Evidence should not be deleted independently of its audit history.
- Approvals should not be deleted.
- Case notes should not be deleted through ordinary reviewer actions.
- Evaluation results should remain associated with their evaluation runs.

## 19.2 Referential Protection

Use RESTRICT on relationships where deletion could invalidate an audit trail.

If a development reset is required, it must operate as an explicit environment-level operation with an appropriate backup.

## 19.3 Future Retention Policy

Real enterprise deployment will require a defined data retention and deletion policy.

That policy must account for:

- Investigation retention.
- Financial record requirements.
- Approval history.
- Audit obligations.
- Personal data.
- Model-provider data exposure.
- Backup retention.

These requirements are outside the current synthetic-data MVP.

---

# 20. Database Testing Requirements

The database layer must be tested independently from Streamlit and the LLM.

## 20.1 Schema Tests

Verify:

- All expected tables exist.
- Required columns exist.
- Primary keys are enforced.
- Foreign keys are enforced.
- Unique constraints work.
- CHECK constraints work.
- Migration history is correct.

## 20.2 Data Validation Tests

Test:

- Invalid invoice amount.
- Invalid currency.
- Negative monetary values.
- Invalid dates.
- Invalid vendor status.
- Invalid purchase order status.
- Invalid policy status.
- Missing vendor references.
- Duplicate identifiers.
- Invalid JSON payloads.

## 20.3 Referential Integrity Tests

Test:

- Case referencing an unknown invoice.
- Investigation referencing an unknown case.
- Evidence referencing an unknown run.
- Tool event referencing an unknown run.
- Approval referencing an unknown run.
- Case note referencing an unrelated approval.
- Evaluation result referencing an unknown evaluation run.

## 20.4 Missing Purchase Order Test

A critical test must verify that:

- An invoice can reference a PO ID that does not exist in `purchase_orders`.
- The invoice record can still be retrieved.
- The PO retrieval tool correctly reports the missing record.
- The evidence ledger does not fabricate a PO record.
- The investigation can escalate to human review.

## 20.5 Approval Integrity Tests

Verify:

- Only permitted roles can approve.
- Pending approvals cannot execute.
- Rejected approvals cannot execute.
- An approval is associated with the correct run.
- An approval cannot authorize an unrelated action.
- A duplicate idempotency key is rejected.
- One approval cannot create multiple case notes.
- Failed writes remain distinguishable from successful writes.

## 20.6 State Isolation Tests

Verify:

- Evidence for Run A is not returned when querying Run B.
- Tool events are scoped by run ID.
- Checkpoints are associated with the correct run.
- Approval records cannot be applied to another run.
- Evaluation scenarios use independent investigation contexts.

## 20.7 Recovery Tests

Verify:

- A valid backup can be restored.
- Migration versions remain consistent.
- Checkpoints remain available.
- Pending approval state is preserved.
- Completed case-note operations are not repeated.
- Database integrity checks succeed after restoration.

---

# 21. MVP Database Scope

## 21.1 Required Tables

The MVP must implement the following application-owned tables.

| Category | Table | Priority |
|---|---|---|
| Enterprise | vendors | P0 |
| Enterprise | invoices | P0 |
| Enterprise | purchase_orders | P0 |
| Enterprise | policies | P0 |
| Application | cases | P0 |
| Application | investigations | P0 |
| Application | evidence_records | P0 |
| Application | tool_events | P0 |
| Application | approvals | P0 |
| Application | case_notes | P0 |
| Application | active_run_lock | P0 |
| Evaluation | evaluation_runs | P0 |
| Evaluation | evaluation_case_results | P0 |
| System | schema_migrations | P0 |

LangGraph checkpoint tables are also mandatory but framework-managed.

## 21.2 Explicitly Excluded Tables

Do not create these tables for the MVP:

| Table | Reason |
|---|---|
| users | Local demonstration roles do not require authenticated user accounts |
| tenants | Multi-tenancy is outside scope |
| organizations | No organization-level ownership requirement |
| chat_messages | Conversation history is not a product requirement |
| memory_store | Structured state and checkpointing are sufficient |
| vector_embeddings | No semantic retrieval requirement |
| documents | Initial enterprise records are structured |
| evaluation_suites | Suite definitions live in version-controlled JSON |
| evaluation_scenarios | Scenario definitions live in version-controlled JSON |
| notifications | No notification integration is required |
| payments | Financial transaction execution is prohibited |
| external_integrations | Real enterprise integrations are excluded |

Do not introduce additional tables unless a concrete product requirement justifies them.

---

# 22. Architecture Decisions Requiring Confirmation

The database design follows the source documents, with the following decisions made explicit.

| ID | Decision | Proposed approach |
|---|---|---|
| DB-001 | Database technology | SQLite |
| DB-002 | Database location | `data/trusttrace.db` |
| DB-003 | Investigation identity | Separate case ID and run ID |
| DB-004 | MVP case-to-run relationship | One investigation run per case |
| DB-005 | Missing PO representation | Invoice PO reference without FK |
| DB-006 | Monetary storage | Decimal strings, calculated with Python Decimal |
| DB-007 | Tolerance source | Structured PO tolerance field |
| DB-008 | Evidence provenance | Immutable source snapshot per run |
| DB-009 | Audit storage | Dedicated tool and approval records |
| DB-010 | Checkpoint storage | LangGraph-managed SQLite tables |
| DB-011 | Authentication | Simulated local roles |
| DB-012 | Row-level security | Application-level scoping for MVP |
| DB-013 | Evaluation definitions | Version-controlled JSON files |
| DB-014 | Evaluation persistence | SQLite run and result records |
| DB-015 | Deletion behavior | Preserve investigation and audit history |

### Important Clarification

The MVP does not implement verified user identity, multi-tenancy or database-native row-level security.

These must be designed explicitly before a real enterprise deployment.

---

# 23. Definition of Done

The database implementation is complete when:

## Database Foundation

- [ ] SQLite database initializes successfully.
- [ ] All required tables exist.
- [ ] Database migrations are versioned.
- [ ] Foreign-key enforcement is enabled.
- [ ] Database connections use configured timeout and transaction behavior.
- [ ] Synthetic data seeding is repeatable.

## Enterprise Data

- [ ] At least 15 synthetic invoice records exist.
- [ ] Related vendor and purchase order records are available.
- [ ] Procurement policy records are available.
- [ ] Missing purchase order scenarios can be represented.
- [ ] Monetary values are handled using Decimal.
- [ ] Invalid data is rejected.

## Investigation Persistence

- [ ] Cases are created correctly.
- [ ] Investigation run IDs are unique.
- [ ] Each MVP case has one run.
- [ ] Evidence records are associated with the correct run.
- [ ] Tool events are persisted in sequence.
- [ ] Investigation history can be queried.

## Approval Persistence

- [ ] Approval records are created.
- [ ] Approval and execution statuses are independent.
- [ ] Reviewer role is validated by application services.
- [ ] Unauthorized actions are rejected.
- [ ] Idempotency constraints work.
- [ ] Duplicate case notes cannot be created through one approval.

## Evaluation Persistence

- [ ] Evaluation runs are recorded.
- [ ] At least 30 scenarios are supported.
- [ ] Individual results are recorded.
- [ ] Metric summaries are based on actual executions.
- [ ] Failed scenarios remain inspectable.
- [ ] Evaluation results are linked to actual investigation runs where applicable.

## Recovery and Security

- [ ] LangGraph checkpoint tables initialize correctly.
- [ ] Interrupted investigations can resume.
- [ ] Cross-investigation data leakage tests pass.
- [ ] SQLite backup and restore work.
- [ ] Integrity checks pass after restoration.
- [ ] Database and environment secrets are excluded from source control.

---

# 24. Final Database Design Principle

TrustTrace must use the database as a reliable record of enterprise information, investigation history, supporting evidence, approval decisions and evaluation outcomes.

LangGraph checkpoints preserve resumable agent execution. Application tables preserve inspectable operational history. Repositories control database access. Application services enforce permissions. Foreign keys, uniqueness constraints and transactions protect data integrity.

The database must not become a storage destination for arbitrary LLM output.

Every persisted record must have a defined purpose, ownership model, validation rule and relationship to the investigation workflow.

**The central database principle is: preserve what the agent accessed, what it concluded, what humans authorized, and what the system actually executed—without confusing temporary model context with authoritative application records.**