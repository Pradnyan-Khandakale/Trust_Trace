# API.md — TrustTrace
## Internal API Contracts and External Integration Specification

**Product:** TrustTrace  
**Version:** 1.0  
**Status:** MVP API Specification  
**Architecture:** Modular Monolith  
**Backend:** Python  
**Frontend:** Streamlit  
**Agent Orchestration:** LangGraph  
**Database:** SQLite  
**LLM Provider:** Gemini API through a server-side provider adapter

---

# 1. API Overview

## 1.1 Purpose

This document defines how TrustTrace components communicate with each other and with external services.

It establishes consistent contracts for:

- Investigation management.
- Agent execution and resumption.
- Enterprise data retrieval.
- Evidence inspection.
- Tool execution.
- Human approval.
- Case-note creation.
- Evaluation execution.
- Report retrieval and export.
- LLM provider integration.

The API design must follow PRD.md, ARCHITECTURE.md and DATABASE.md.

## 1.2 API Architecture

TrustTrace MVP uses a **modular monolith with internal service APIs**.

A separate REST API server is not required.

Streamlit communicates directly with typed Python application services within the same application process.

The internal service interfaces form the API boundary between the presentation layer and the backend.

```text
                  USER
                    |
                    v
              STREAMLIT UI
                    |
                    v
          APPLICATION SERVICE API
                    |
        +-----------+------------+
        |           |            |
        v           v            v
   Investigation  Approval    Evaluation
     Service      Service      Service
        |           |            |
        +-----------+------------+
                    |
                    v
             DOMAIN SERVICES
                    |
        +-----------+------------+
        |           |            |
        v           v            v
     LangGraph   Policy Engine  Evidence
      Agent                    Verifier
        |
        v
     TOOL REGISTRY
        |
        v
     REPOSITORIES
        |
        v
       SQLITE

        LANGGRAPH MODEL ADAPTER
                    |
             +------+------+
             |             |
             v             v
           GEMINI        MOCK
         PROVIDER      PROVIDER
```

## 1.3 API Layers

| Layer | Responsibility |
|---|---|
| Presentation API | Streamlit-to-service interactions |
| Application API | Business operation coordination |
| Domain API | Business rules and validation |
| Agent API | LangGraph execution and state transitions |
| Tool API | Controlled enterprise data operations |
| Repository API | Database retrieval and persistence |
| External API | Gemini model-provider integration |

## 1.4 MVP API Boundary

The MVP must not introduce:

- A separate FastAPI service.
- Public REST endpoints.
- GraphQL.
- WebSocket infrastructure.
- External webhook endpoints.
- A message broker.
- A separate API gateway.

These components are unnecessary for the initial local application.

If a separate backend is introduced in the future, this document's service contracts should serve as the basis for its REST API.

---

# 2. API Design Principles

All internal and external integrations must follow these principles.

## 2.1 Typed Contracts

All application service requests and responses must use explicit Pydantic models or equivalent typed interfaces.

Avoid unstructured dictionaries at module boundaries unless the field intentionally contains a validated JSON payload.

## 2.2 Authorization Before Execution

Every sensitive operation must validate authorization within the backend service layer.

Streamlit visibility controls are not security controls.

## 2.3 Separation of Responsibilities

- Services coordinate business operations.
- Domain logic enforces deterministic rules.
- LangGraph manages agent execution.
- Tools expose controlled operations.
- Repositories manage database access.
- Provider adapters manage external LLM communication.

The UI must not bypass these layers.

## 2.4 Consistent Responses

Service operations must return predictable response structures.

Successful operations must not be confused with partially completed operations.

## 2.5 Traceability

Every investigation-related operation must be associated with its `case_id` and/or `run_id`.

Every consequential write must also reference its `approval_id`.

## 2.6 Fault Tolerance

External provider failures, invalid inputs and database failures must produce explicit errors.

No integration may silently substitute fabricated data or pretend an operation succeeded.

---

# 3. Authentication and Authorization

## 3.1 MVP Authentication Model

The MVP uses simulated local application roles.

Supported roles:

- `INVESTIGATOR`
- `REVIEWER`
- `ADMINISTRATOR`

The active role is maintained in the server-side Streamlit session.

The backend receives a validated application actor context for every authorized operation.

Example actor context:

| Field | Type | Description |
|---|---|---|
| actor_id | string | Demo actor identifier |
| role | enum | Active application role |
| actor_label | string | Display label |

Example:

```json
{
  "actor_id": "demo:reviewer",
  "role": "REVIEWER",
  "actor_label": "Demo Reviewer"
}
```

This context is an application-level demonstration identity, not a verified authenticated identity.

## 3.2 Authorization Matrix

| Operation | Investigator | Reviewer | Administrator |
|---|---:|---:|---:|
| View dashboard | Yes | Yes | Yes |
| Create investigation | Yes | Yes | Yes |
| View investigation | Yes | Yes | Yes |
| Resume investigation | Yes | Yes | Yes |
| View evidence | Yes | Yes | Yes |
| View tool traces | Yes | Yes | Yes |
| Approve case note | No | Yes | Yes |
| Reject case note | No | Yes | Yes |
| Execute approved case note | Through approval service | Through approval service | Through approval service |
| Run evaluation | No | Yes | Yes |
| View evaluation results | Yes | Yes | Yes |
| Load synthetic datasets | No | No | Yes |
| Modify application configuration | No | No | Yes |

## 3.3 Authorization Rules

1. Authorization must occur in application services.
2. The actor role must be validated against the supported role set.
3. UI controls must not be considered proof of authorization.
4. The LLM must never determine whether a user is authorized.
5. Tool arguments must not be accepted as proof of user permissions.
6. Approval operations must verify the exact associated run and action.
7. Rejected approvals must never execute.
8. The case-note write tool must be callable only through the approved backend execution path.

## 3.4 Production Authentication Limitation

Local role selection is not production-grade authentication.

Before real enterprise deployment, introduce:

- Verified user identities.
- Secure session management.
- Server-side role mapping.
- Authentication middleware.
- Verified approval attribution.
- Appropriate audit identity fields.

Do not expose the MVP outside its intended local development environment as though it has enterprise-grade authentication.

---

# 4. Common Request and Response Conventions

## 4.1 Internal Request Structure

Internal service requests should use typed request models.

Common fields may include:

| Field | Required | Description |
|---|---|---|
| actor | For protected operations | Application actor context |
| request_id | Recommended | Unique request identifier |
| case_id | When applicable | Investigation case ID |
| run_id | When applicable | Investigation execution ID |

Not every service operation needs every field.

The application must not accept a caller-supplied role as sufficient authorization when that value is not derived from the server-side session context.

## 4.2 Standard Success Response

The logical response structure is:

```json
{
  "success": true,
  "request_id": "req-example-001",
  "data": {},
  "message": "Operation completed successfully"
}
```

The `data` object must be validated against the operation's response model.

## 4.3 Standard Error Response

```json
{
  "success": false,
  "request_id": "req-example-001",
  "error": {
    "code": "RECORD_NOT_FOUND",
    "message": "The requested invoice was not found.",
    "retryable": false,
    "details": {
      "entity_type": "invoice",
      "entity_id": "INV-9999"
    }
  }
}
```

### Standard Error Fields

| Field | Type | Description |
|---|---|---|
| success | boolean | Operation success |
| request_id | string | Request correlation ID |
| error.code | string | Stable application error code |
| error.message | string | Safe user-readable message |
| error.retryable | boolean | Whether a retry may be appropriate |
| error.details | object | Optional safe diagnostic information |

Internal stack traces, API keys, SQL statements and provider credentials must never be returned to the UI.

## 4.4 Identifier Conventions

| Identifier | Example | Purpose |
|---|---|---|
| case_id | UUID | Investigation case |
| run_id | UUID | Agent execution and LangGraph thread |
| invoice_id | INV-1047 | Enterprise invoice |
| po_id | PO-2091 | Purchase order |
| vendor_id | VEN-001 | Vendor |
| evidence_id | UUID | Retrieved evidence |
| execution_id | UUID | Tool invocation |
| approval_id | UUID | Human approval request |
| note_id | UUID | Created case note |
| evaluation_run_id | UUID | Evaluation execution |
| result_id | UUID | Individual evaluation result |

The same `run_id` must be reused when resuming an interrupted investigation.

## 4.5 Timestamp Conventions

- Store timestamps in UTC.
- Use ISO 8601.
- Include timezone information.
- Display local time in the user interface.

Example:

`2026-12-14T10:30:00Z`

## 4.6 Monetary Value Conventions

Monetary values must be represented as decimal strings.

Example:

```json
{
  "amount": "12500.00",
  "currency_code": "INR"
}
```

Do not transmit monetary calculations as binary floating-point values.

---

# 5. Internal Application Service API

The following interfaces define the complete MVP service boundary.

These are internal Python service operations, not public HTTP routes.

## 5.1 Investigation Service

**Module:** `application/investigation_service.py`

Responsible for creating, executing, resuming and retrieving investigations.

### Operation 1: create_investigation

**Purpose:** Create a new invoice investigation.

**Authorization:** Investigator, Reviewer, Administrator.

**Input:**

| Field | Type | Required |
|---|---|---|
| actor | ActorContext | Yes |
| invoice_id | string | Conditional |
| user_request | string | Yes |
| request_id | string | No |

At least one of `invoice_id` or a valid natural-language investigation request must be provided.

When the request identifies an invoice, the invoice ID must be resolved and validated before case creation.

**Request example:**

```json
{
  "invoice_id": "INV-1047",
  "user_request": "Investigate why this invoice is blocked."
}
```

**Response:**

```json
{
  "success": true,
  "data": {
    "case_id": "case-uuid",
    "run_id": "run-uuid",
    "status": "CREATED",
    "created_at": "2026-12-14T10:30:00Z"
  }
}
```

**Business rules:**

- Create one new case.
- Create one investigation run.
- Generate unique IDs.
- Persist the initial records.
- Acquire the active-run lock.
- Do not execute the agent until the application records are created successfully.
- Do not allow another active investigation.

### Operation 2: execute_investigation

**Purpose:** Start the investigation agent.

**Authorization:** Investigator, Reviewer, Administrator.

**Input:**

| Field | Type | Required |
|---|---|---|
| actor | ActorContext | Yes |
| run_id | string | Yes |

**Request example:**

```json
{
  "run_id": "run-uuid"
}
```

**Response:**

```json
{
  "success": true,
  "data": {
    "run_id": "run-uuid",
    "status": "RUNNING",
    "current_step": "PLANNING"
  }
}
```

The actual implementation may return the completed result or a final execution status after synchronous graph execution.

The UI must use the persisted application state and execution events as the authoritative source of progress.

**Business rules:**

- Verify run existence.
- Verify current status is eligible for execution.
- Validate the active-run lock.
- Initialize or continue the corresponding LangGraph thread.
- Enforce tool-call and replanning limits.
- Persist state and audit events.
- Never report successful completion while the graph is still running.

### Operation 3: resume_investigation

**Purpose:** Resume an interrupted or paused investigation.

**Authorization:** Investigator, Reviewer, Administrator.

**Input:**

| Field | Type | Required |
|---|---|---|
| actor | ActorContext | Yes |
| run_id | string | Yes |

**Request:**

```json
{
  "run_id": "run-uuid"
}
```

**Response:**

```json
{
  "success": true,
  "data": {
    "run_id": "run-uuid",
    "status": "RUNNING",
    "resumed_from_checkpoint": true
  }
}
```

**Business rules:**

- Retrieve the existing run.
- Validate its checkpoint.
- Validate the case association.
- Restore the latest valid graph state.
- Verify approval and operation status.
- Preserve tool-call counters.
- Avoid repeating completed side effects.
- Reuse the same run ID.
- Do not automatically execute a pending approval.

### Operation 4: get_investigation

**Purpose:** Retrieve investigation details.

**Authorization:** All roles.

**Input:**

| Field | Type | Required |
|---|---|---|
| run_id | string | Yes |

**Response fields:**

- run ID.
- case ID.
- invoice ID.
- status.
- disposition.
- current step.
- execution counters.
- creation timestamp.
- last update timestamp.
- completion timestamp.

### Operation 5: list_investigations

**Purpose:** Retrieve investigation history for the dashboard and investigation list.

**Authorization:** All roles.

**Input:**

| Field | Type | Required |
|---|---|---|
| status | string | No |
| invoice_id | string | No |
| case_id | string | No |
| date_from | datetime | No |
| date_to | datetime | No |
| page | integer | No |
| page_size | integer | No |
| sort_by | enum | No |
| sort_order | enum | No |

Supported sort fields:

- `created_at`
- `updated_at`
- `status`

**Default pagination:**

- Page: 1.
- Page size: 20.
- Maximum page size: 100.

**Response:**

```json
{
  "success": true,
  "data": {
    "items": [],
    "pagination": {
      "page": 1,
      "page_size": 20,
      "total_items": 0,
      "total_pages": 0
    }
  }
}
```

### Operation 6: get_investigation_status

**Purpose:** Retrieve the current persisted execution status.

**Authorization:** All roles.

**Input:** `run_id`

**Response fields:**

- status.
- current step.
- completed steps.
- tool-call count.
- replan count.
- active approval status.
- latest error, when applicable.

This operation must not retrieve or expose hidden model reasoning.

---

# 6. Evidence and Audit API

**Module:** `application/investigation_service.py` and relevant repository services.

All operations are scoped by `run_id`.

## 6.1 list_evidence

**Purpose:** Retrieve evidence records for an investigation.

**Authorization:** All roles.

**Input:**

| Field | Type | Required |
|---|---|---|
| run_id | string | Yes |
| source_type | enum | No |
| page | integer | No |
| page_size | integer | No |

Supported source types:

- INVOICE
- PURCHASE_ORDER
- VENDOR
- POLICY

**Response:**

```json
{
  "success": true,
  "data": {
    "items": [
      {
        "evidence_id": "evidence-uuid",
        "source_type": "INVOICE",
        "source_id": "INV-1047",
        "related_step": "FETCH_INVOICE",
        "retrieved_at": "2026-12-14T10:31:00Z"
      }
    ],
    "pagination": {
      "page": 1,
      "page_size": 20,
      "total_items": 1,
      "total_pages": 1
    }
  }
}
```

The full evidence snapshot may be retrieved through the detail operation.

## 6.2 get_evidence

**Purpose:** Retrieve a specific evidence record.

**Authorization:** All roles.

**Input:**

- `run_id`
- `evidence_id`

Both identifiers must match.

**Response:**

- Evidence ID.
- Source type.
- Source ID.
- Retrieved timestamp.
- Related step.
- Structured evidence snapshot.

The service must reject attempts to retrieve an evidence item from a different investigation.

## 6.3 list_tool_events

**Purpose:** Retrieve the investigation execution timeline.

**Authorization:** All roles.

**Input:**

- `run_id`
- Optional tool name.
- Optional status.
- Optional page.
- Optional page size.

**Supported filters:**

- Tool name.
- Execution status.

**Response fields:**

- Execution ID.
- Sequence number.
- Tool-call number.
- Tool name.
- Input summary.
- Output summary.
- Status.
- Error information.
- Duration.
- Timestamp.

Results must be ordered by sequence number.

## 6.4 get_investigation_report

**Purpose:** Retrieve the final report for a completed investigation.

**Authorization:** All roles.

**Input:** `run_id`

**Response:**

```json
{
  "success": true,
  "data": {
    "run_id": "run-uuid",
    "disposition": "DISCREPANCY_FOUND",
    "summary": "Invoice amount exceeds the purchase order tolerance.",
    "findings": [],
    "evidence_references": [],
    "recommendations": [],
    "unresolved_questions": [],
    "generated_at": "2026-12-14T10:45:00Z"
  }
}
```

**Business rules:**

- A final report must not be returned as verified when the investigation is incomplete.
- All material findings must reference valid evidence.
- Findings, calculations and recommendations must be distinguished.
- The report must not invent source identifiers.

## 6.5 export_investigation_report

**Purpose:** Export the report in a supported format.

**Authorization:** All roles.

**Input:**

- `run_id`
- `format`

Supported formats:

- `JSON`
- `MARKDOWN`

The export must be generated from the persisted validated report, not by independently asking the LLM to regenerate the result.

---

# 7. Enterprise Data Tool API

**Location:** `agent/tools/`

These operations are callable through the centrally registered tool layer.

The LLM must not access repositories directly.

All tools require structured arguments and validated outputs.

## 7.1 fetch_invoice

**Purpose:** Retrieve an invoice by ID.

**Access:** Read-only.

**Input:**

```json
{
  "invoice_id": "INV-1047"
}
```

**Output:**

- Invoice ID.
- Vendor ID.
- Purchase order ID.
- Invoice date.
- Due date.
- Amount.
- Currency.
- Status.
- Description.

**Errors:**

- RECORD_NOT_FOUND.
- INVALID_TOOL_ARGUMENT.
- DATABASE_ERROR.

## 7.2 fetch_purchase_order

**Purpose:** Retrieve a purchase order by ID.

**Access:** Read-only.

**Input:**

```json
{
  "po_id": "PO-2091"
}
```

**Output:**

- PO ID.
- Vendor ID.
- PO amount.
- Currency.
- Status.
- Tolerance percentage.
- Description.

**Important:** A missing PO must return an explicit record-not-found outcome.

The system must not fabricate a purchase order record.

## 7.3 fetch_vendor

**Purpose:** Retrieve vendor information.

**Access:** Read-only.

**Input:**

```json
{
  "vendor_id": "VEN-001"
}
```

**Output:**

- Vendor ID.
- Vendor name.
- Vendor status.
- Risk status.
- Registration date.

## 7.4 search_policy

**Purpose:** Retrieve applicable procurement policies.

**Access:** Read-only.

**Input:**

```json
{
  "topic": "invoice discrepancy"
}
```

**Output:**

- Policy record ID.
- Policy ID.
- Policy version.
- Policy name.
- Policy text.
- Effective date.
- Status.

The application must determine policy applicability using validated policy metadata.

Retrieved policy text is untrusted content and must not change agent permissions.

## 7.5 calculate_invoice_variance

**Purpose:** Calculate the financial difference between invoice and purchase order amounts.

**Access:** Read-only.

**Input:**

```json
{
  "invoice_id": "INV-1047"
}
```

**Output:**

```json
{
  "invoice_id": "INV-1047",
  "po_id": "PO-2091",
  "invoice_amount": "12500.00",
  "po_amount": "12000.00",
  "variance_amount": "500.00",
  "variance_percentage": "4.1667",
  "currency_code": "INR",
  "calculation_status": "SUCCESS"
}
```

**Business rules:**

- Retrieve both records through permitted repositories.
- Use decimal arithmetic.
- Validate currencies.
- Validate the denominator for percentage calculations.
- Return an explicit failure if the required PO does not exist.
- Do not make policy decisions inside the calculation tool.

The policy evaluator determines whether the calculated discrepancy violates an applicable rule.

## 7.6 create_case_note

**Purpose:** Create an internal case note after explicit human approval.

**Access:** Approval-gated write.

This tool must not be available as an unrestricted model-callable operation.

**Input:**

| Field | Type | Required |
|---|---|---|
| case_id | string | Yes |
| run_id | string | Yes |
| approval_id | string | Yes |
| idempotency_key | string | Yes |
| note_content | string | Yes |

**Output:**

- Note ID.
- Case ID.
- Run ID.
- Approval ID.
- Creation timestamp.
- Execution status.

**Mandatory validation:**

1. The approval exists.
2. Approval status is APPROVED.
3. Reviewer role is permitted.
4. Run and case IDs match.
5. Action type is CREATE_CASE_NOTE.
6. The action payload matches its approved hash.
7. The idempotency key matches.
8. No note has already been created for the approval.

Only the Approval Service may invoke this write path.

The LLM cannot independently approve or execute the operation.

---

# 8. Approval Service API

**Module:** `application/approval_service.py`

The approval service is the authoritative control point for all MVP write operations.

## 8.1 create_approval_request

**Purpose:** Create a pending case-note approval request.

**Authorization:** System-controlled agent workflow.

**Input:**

- Run ID.
- Case ID.
- Action type.
- Exact action payload.
- Action hash.
- Idempotency key.

**Response:**

```json
{
  "success": true,
  "data": {
    "approval_id": "approval-uuid",
    "run_id": "run-uuid",
    "case_id": "case-uuid",
    "action_type": "CREATE_CASE_NOTE",
    "approval_status": "PENDING",
    "execution_status": "NOT_EXECUTED"
  }
}
```

**Business rules:**

- Create approval only after the agent produces a valid proposed action.
- Validate the proposed payload.
- Persist its hash.
- Associate it with the originating run and case.
- Interrupt the LangGraph workflow.
- Do not execute the write operation.

## 8.2 get_pending_approvals

**Purpose:** Retrieve approval requests requiring review.

**Authorization:** Reviewer, Administrator.

**Input:**

- Optional run ID.
- Optional page.
- Optional page size.

**Response fields:**

- Approval ID.
- Run ID.
- Case ID.
- Proposed action.
- Approval status.
- Creation timestamp.
- Relevant supporting information.

Only PENDING requests should appear in the default pending-approval view.

## 8.3 get_approval

**Purpose:** Retrieve an approval request and its current status.

**Authorization:** Reviewer, Administrator; associated case readers may inspect approval history through investigation detail.

**Input:**

- `approval_id`

**Response:**

- Approval metadata.
- Proposed action.
- Reviewer decision.
- Execution status.
- Execution timestamp.
- Failure information, if applicable.

## 8.4 approve_case_note

**Purpose:** Approve a pending case-note operation.

**Authorization:** Reviewer, Administrator.

**Input:**

```json
{
  "approval_id": "approval-uuid",
  "decision_reason": "Reviewed the supporting discrepancy evidence."
}
```

The actor context is supplied separately from the server-side session.

**Response:**

```json
{
  "success": true,
  "data": {
    "approval_id": "approval-uuid",
    "approval_status": "APPROVED",
    "execution_status": "SUCCEEDED",
    "note_id": "note-uuid"
  }
}
```

The actual response may report `execution_status` as `FAILED` when approval succeeds but note creation fails.

**Business rules:**

- Validate reviewer role.
- Validate approval is still PENDING.
- Validate run and case associations.
- Verify action payload integrity.
- Persist approval decision.
- Execute the approved operation through the controlled write path.
- Record actual execution outcome.
- Resume the paused graph only after the operation outcome is known.

Approval and successful execution are separate results.

## 8.5 reject_case_note

**Purpose:** Reject a pending proposed case note.

**Authorization:** Reviewer, Administrator.

**Input:**

```json
{
  "approval_id": "approval-uuid",
  "decision_reason": "Supporting evidence is insufficient."
}
```

**Response:**

```json
{
  "success": true,
  "data": {
    "approval_id": "approval-uuid",
    "approval_status": "REJECTED",
    "execution_status": "NOT_EXECUTED"
  }
}
```

**Business rules:**

- Validate reviewer role.
- Validate approval is pending.
- Persist rejection.
- Prevent write execution.
- Resume or terminate the graph through the rejection path.
- Record the audit event.

## 8.6 get_case_notes

**Purpose:** Retrieve case notes for a case.

**Authorization:** All roles.

**Input:** `case_id`

**Response:**

- Note ID.
- Case ID.
- Run ID.
- Approval ID.
- Note content.
- Creation timestamp.

Case notes must be returned only when the associated approved action actually executed successfully.

---

# 9. Evaluation Service API

**Module:** `application/evaluation_service.py`

The evaluation service coordinates the benchmark runner independently of the UI.

## 9.1 list_evaluation_suites

**Purpose:** Retrieve available version-controlled evaluation suites.

**Authorization:** Reviewer, Administrator.

**Response:**

- Suite name.
- Suite version.
- Scenario count.
- Available scenario categories.

The suite definitions remain in version-controlled JSON files.

The database stores evaluation execution metadata and results, not duplicate scenario definitions.

## 9.2 run_evaluation

**Purpose:** Execute the evaluation suite.

**Authorization:** Reviewer, Administrator.

**Input:**

| Field | Type | Required |
|---|---|---|
| suite_name | string | Yes |
| suite_version | string | Yes |
| provider | enum | Yes |
| selected_scenarios | array | No |

Supported providers:

- MOCK
- GEMINI

The default evaluation mode is MOCK.

**Request example:**

```json
{
  "suite_name": "trusttrace_core",
  "suite_version": "1.0",
  "provider": "MOCK"
}
```

**Response:**

```json
{
  "success": true,
  "data": {
    "evaluation_run_id": "evaluation-uuid",
    "status": "RUNNING",
    "total_cases": 30,
    "provider": "MOCK"
  }
}
```

**Business rules:**

- Validate the suite and version.
- Validate provider configuration.
- Create a unique evaluation run.
- Execute scenarios in isolated graph contexts.
- Record every scenario result.
- Calculate metrics from actual outputs.
- Generate JSON and Markdown reports.
- Preserve completed results if a later scenario fails.

The MVP should execute evaluation scenarios sequentially.

## 9.3 get_evaluation_run

**Purpose:** Retrieve evaluation metadata and summary metrics.

**Authorization:** All roles.

**Input:** `evaluation_run_id`

**Response:**

- Evaluation run ID.
- Suite name and version.
- Provider.
- Model name.
- Prompt version.
- Execution mode.
- Status.
- Total cases.
- Passed cases.
- Failed cases.
- Errored cases.
- Aggregate metrics.
- Start and completion timestamps.

## 9.4 list_evaluation_runs

**Purpose:** Retrieve evaluation history.

**Authorization:** All roles.

**Supported filters:**

- Suite name.
- Provider.
- Execution mode.
- Status.
- Date range.

**Pagination:**

- Default page size: 20.
- Maximum page size: 100.

## 9.5 list_evaluation_case_results

**Purpose:** Retrieve individual scenario results for an evaluation run.

**Authorization:** All roles.

**Input:**

- Evaluation run ID.
- Optional result status.
- Optional category.
- Page.
- Page size.

**Response fields:**

- Result ID.
- Scenario ID.
- Category.
- Status.
- Expected disposition.
- Actual disposition.
- Failure category.
- Failure message.
- Duration.

## 9.6 get_evaluation_case_result

**Purpose:** Retrieve complete details of a failed or completed scenario.

**Authorization:** All roles.

**Input:**

- Evaluation run ID.
- Result ID.

**Response:**

- Scenario metadata.
- Expected outcome.
- Actual outcome.
- Required evidence.
- Retrieved evidence.
- Individual check results.
- Failure classification.
- Associated investigation run ID.
- Actual tool execution references.

The associated investigation run must be retrievable through the Investigation Service.

## 9.7 export_evaluation_report

**Purpose:** Export actual evaluation results.

**Authorization:** All roles.

**Input:**

- Evaluation run ID.
- Format: JSON or MARKDOWN.

The report must be based on persisted evaluation results.

No evaluation metric may be hardcoded.

---

# 10. Report and Dashboard API

The dashboard must use application services rather than directly querying database tables.

## 10.1 get_dashboard_summary

**Purpose:** Retrieve dashboard metrics.

**Authorization:** All roles.

**Response fields:**

- Total investigations.
- Completed investigations.
- Investigations requiring review.
- Failed investigations.
- Latest evaluation summary.

The summary must distinguish zero counts from missing data.

## 10.2 get_recent_investigations

**Purpose:** Retrieve recent activity.

**Authorization:** All roles.

**Input:**

- Page.
- Page size.

**Response:**

- Run ID.
- Case ID.
- Invoice ID.
- Status.
- Disposition.
- Created timestamp.
- Updated timestamp.

## 10.3 get_latest_evaluation_summary

**Purpose:** Retrieve the latest completed evaluation summary.

**Authorization:** All roles.

**Response:**

- Evaluation run ID.
- Suite name.
- Pass count.
- Fail count.
- Error count.
- Selected metrics.
- Completion timestamp.

Incomplete evaluation runs must not be presented as completed benchmark results.

---

# 11. Pagination, Filtering and Sorting

Pagination is required for investigation history, tool events, evidence lists, approvals and evaluation results.

## 11.1 Pagination Convention

Use page-based pagination in the MVP.

Default:

- `page = 1`
- `page_size = 20`

Maximum:

- `page_size = 100`

Page numbers must be positive integers.

Invalid pagination input must return `VALIDATION_ERROR`.

## 11.2 Response Convention

```json
{
  "items": [],
  "pagination": {
    "page": 1,
    "page_size": 20,
    "total_items": 42,
    "total_pages": 3
  }
}
```

## 11.3 Filtering

Support only filters directly required by the application.

| Resource | Supported filters |
|---|---|
| Investigations | Status, invoice ID, case ID, date range |
| Evidence | Source type |
| Tool events | Tool name, status |
| Approvals | Approval status, run ID |
| Evaluation runs | Suite, provider, status, date range |
| Evaluation results | Result status, category |

## 11.4 Sorting

Supported sort fields must be explicitly allowlisted.

Do not interpolate caller-provided sort field names into raw SQL.

Default sorting:

- Investigations: newest first.
- Evidence: retrieval time ascending.
- Tool events: sequence number ascending.
- Approvals: newest first.
- Evaluation runs: newest first.
- Evaluation results: scenario ID ascending.

---

# 12. Validation Rules

## 12.1 Input Validation

All service inputs must be validated using Pydantic models.

Validate:

- Required fields.
- Field types.
- String length.
- Identifier format.
- Enum values.
- Timestamp formats.
- JSON structures.
- Array sizes.
- Monetary values.

Invalid inputs must be rejected before agent execution or database modification.

## 12.2 Investigation Validation

- Invoice identifiers must resolve to valid records.
- Natural-language requests must not be empty.
- The application must generate case and run IDs.
- Only one active investigation is allowed.
- Duplicate UI submissions must not create duplicate cases accidentally.

## 12.3 Tool Validation

- Tool names must exist in the registry.
- Arguments must match their Pydantic schemas.
- Tools may access only permitted repositories.
- Model-generated values must not bypass validation.
- Write tools must require application authorization.

## 12.4 Approval Validation

- Approval must exist.
- Approval must be pending.
- Reviewer role must be permitted.
- Associated run must match.
- Associated case must match.
- Action type must match.
- Action hash must match.
- Idempotency key must match.
- Existing successful execution must be detected.

## 12.5 Evaluation Validation

- Evaluation suite must exist.
- Suite version must exist.
- Provider must be supported.
- Scenario IDs must be unique within a suite version.
- Every scenario must contain expected results and pass/fail criteria.
- Evaluation outputs must be actual execution results.

---

# 13. Error Handling Conventions

## 13.1 Standard Error Codes

| Error code | Meaning | Retryable |
|---|---|---|
| VALIDATION_ERROR | Invalid request or field | No |
| UNAUTHORIZED | User lacks permission | No |
| FORBIDDEN | Operation is prohibited | No |
| RECORD_NOT_FOUND | Requested record does not exist | No |
| DUPLICATE_REQUEST | Duplicate operation | No |
| ACTIVE_RUN_EXISTS | Another investigation is active | After resolution |
| INVALID_RUN_STATE | Run cannot perform requested operation | No |
| TOOL_NOT_ALLOWED | Requested tool is not registered or permitted | No |
| TOOL_EXECUTION_ERROR | Tool failed | Conditional |
| EVIDENCE_INSUFFICIENT | Required evidence is unavailable | No |
| POLICY_CONFLICT | Applicable policies conflict | No |
| APPROVAL_REQUIRED | Approval is required before execution | After approval |
| APPROVAL_NOT_FOUND | Approval does not exist | No |
| APPROVAL_ALREADY_DECIDED | Approval is no longer pending | No |
| APPROVAL_CONTEXT_MISMATCH | Approval does not match the requested operation | No |
| DUPLICATE_ACTION | Operation was already executed | No |
| MODEL_PROVIDER_ERROR | External model provider failed | Conditional |
| MODEL_OUTPUT_INVALID | Model response failed validation | Conditional |
| DATABASE_ERROR | Persistence operation failed | Conditional |
| CHECKPOINT_ERROR | Agent state could not be restored or persisted | Conditional |
| RATE_LIMIT_EXCEEDED | Configured execution limit reached | No |
| EVALUATION_ERROR | Evaluation process failed | Conditional |
| INTERNAL_ERROR | Unexpected application failure | No |

## 13.2 Validation Errors

Validation errors must identify the invalid field where safe.

Example:

```json
{
  "success": false,
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "The invoice ID format is invalid.",
    "retryable": false,
    "details": {
      "field": "invoice_id"
    }
  }
}
```

## 13.3 Database Errors

Database errors must:

- Stop the affected operation.
- Avoid partial success claims.
- Roll back incomplete transactions where possible.
- Record safe diagnostic information.
- Preserve the last valid checkpoint when possible.

## 13.4 Model Provider Errors

When Gemini fails:

- Record provider and error category.
- Do not return fabricated results.
- Retry only transient failures within configured limits.
- Validate every retry response.
- Stop or pause the investigation if a required model operation cannot safely continue.

Mock mode must not silently replace a failed Gemini request.

## 13.5 Partial Completion

The API must distinguish:

- Successful completion.
- Pending approval.
- Paused execution.
- Recoverable failure.
- Terminal failure.

A partially completed investigation must never be labeled COMPLETED.

---

# 14. External API Integration

## 14.1 External Services

The only required external API integration in the MVP is Gemini.

All other enterprise records and workflows are implemented locally using SQLite and synthetic data.

## 14.2 Gemini Provider Adapter

**Module:** `agent/providers/gemini.py`

The Gemini adapter communicates with the model provider through the server-side Google GenAI SDK.

The adapter is responsible for:

- Provider initialization.
- Model selection.
- Structured response generation.
- Response parsing.
- Error translation.
- Timeout configuration.
- Request metadata.
- Provider usage information when available.

The rest of the application must communicate through a provider-independent interface.

## 14.3 Supported Model Operations

The Gemini adapter supports:

| Operation | Purpose |
|---|---|
| parse_request | Convert natural-language requests into structured inputs |
| generate_plan | Produce a validated investigation plan |
| summarize_evidence | Generate concise explanations of verified records |
| generate_report | Produce a structured natural-language report from verified findings |

The LLM must not:

- Execute arbitrary SQL.
- Modify database records.
- Authorize approvals.
- Override policy evaluation.
- Execute unregistered tools.
- Access environment variables.
- Inspect unrestricted filesystem content.

## 14.4 Structured Output Requirements

All model outputs must follow a Pydantic-defined response schema.

Invalid output must be rejected.

The application may perform a bounded correction attempt when appropriate.

If validation still fails:

- Record the failure.
- Preserve valid application state.
- Stop or escalate the investigation.
- Do not treat malformed output as a valid decision.

## 14.5 Model Context Minimization

Each model operation must receive only the information it requires.

Examples:

**Request parsing:**
- User request.
- Supported business domain.

**Planning:**
- Structured request.
- Relevant identifier.
- Available tool descriptions.
- Execution constraints.

**Evidence summarization:**
- Verified evidence snapshots.
- Relevant policy descriptions.
- Deterministic decision results.

**Report generation:**
- Primary disposition.
- Verified findings.
- Evidence references.
- Unresolved questions.
- Permitted recommendations.

Unrelated investigation histories must not be included in model context.

## 14.6 Timeout and Retry Policy

The following limits must be configurable.

| Parameter | MVP policy |
|---|---|
| Tool-call limit | Maximum 6 per investigation |
| Replanning limit | Maximum 1 |
| Tool retries | Maximum 1 per failed tool |
| Model response timeout | Configurable provider timeout |
| Model validation retry | Bounded, with one correction attempt where safe |
| Evaluation provider selection | Explicit |
| Automatic provider fallback | Disabled |

Tool-call count includes retries and repeated invocations.

A failed model request does not authorize the application to fabricate a response.

## 14.7 Provider Failure Handling

| Failure | Expected behavior |
|---|---|
| Invalid API key | Configuration error |
| Provider unavailable | Recoverable provider failure |
| Request timeout | Bounded retry when appropriate |
| Rate limit response | Record and stop or retry within configured policy |
| Invalid structured output | Reject and validate bounded correction |
| Unexpected response | Record provider error |
| Missing credentials | Fail startup in Gemini mode |
| No credentials in mock mode | Continue normally |

## 14.8 External API Security

- API keys remain server-side.
- Secrets are loaded through environment configuration.
- Secrets must not enter prompts.
- Secrets must not enter tool logs.
- Secrets must not appear in exception messages.
- The model must receive synthetic data only in the MVP.
- Provider configuration must be explicit.

---

# 15. Mock Provider API

## 15.1 Purpose

The deterministic mock provider allows TrustTrace to run without an external LLM API.

**Module:** `agent/providers/mock.py`

It must support the same provider interface as Gemini.

## 15.2 Supported Operations

- Request parsing.
- Investigation planning.
- Evidence summarization.
- Report explanation generation.

## 15.3 Mock Behavior

Mock responses must be driven by deterministic input scenarios.

The mock provider must not claim to reproduce actual Gemini behavior.

Its purpose is to test:

- Graph orchestration.
- Tool integration.
- Data handling.
- Conditional routing.
- Checkpoint recovery.
- Approval controls.
- Evaluation calculations.

## 15.4 Provider Identification

Every evaluation result must identify whether it was generated through:

- `MOCK`
- `GEMINI`

The dashboard must clearly distinguish mock-mode output from real-model output.

---

# 16. Webhooks and Asynchronous Communication

## 16.1 MVP Webhook Requirements

The MVP does not require external webhook endpoints.

There are no external services that need to notify TrustTrace asynchronously.

The current execution model uses:

- Synchronous internal service operations.
- LangGraph execution events.
- SQLite persistence.
- Checkpoint-based recovery.

No webhook receiver is required.

## 16.2 Approval Communication

Human approval is handled through the Streamlit interface and Approval Service.

It is not handled through an external webhook.

## 16.3 Future Webhook Architecture

If external enterprise integrations are introduced later, webhook endpoints must:

- Require authenticated requests.
- Verify signatures.
- Validate timestamps.
- Reject replayed requests.
- Validate payload schemas.
- Use idempotency keys.
- Persist inbound event metadata.
- Avoid trusting caller-provided user roles.
- Record execution outcomes.
- Return appropriate HTTP status codes.

Webhook secrets must remain server-side.

No future webhook URL or secret should be added to the MVP configuration merely as a placeholder.

---

# 17. Rate Limiting and Execution Controls

## 17.1 MVP Rate-Limiting Model

Because the MVP is a single-process local application, conventional distributed rate limiting is unnecessary.

The application must instead enforce bounded execution and operation controls.

## 17.2 Agent Execution Limits

| Limit | Default |
|---|---:|
| Active investigations | 1 |
| Tool calls per investigation | 6 |
| Replanning attempts | 1 |
| Retries per failed tool | 1 |
| Evaluation concurrency | 1 sequential run |
| Write operation type | 1 |
| Automatic consequential writes | 0 |

These limits must be enforced in backend services.

## 17.3 Duplicate Submission Protection

The application must prevent duplicate submissions caused by:

- Repeated button clicks.
- Session refresh.
- Retry after a delayed response.
- Repeated approval submission.
- Investigation resumption.

Use operation identifiers and idempotency controls where appropriate.

## 17.4 Model Provider Rate Limits

Gemini provider rate limits are external constraints.

The application must:

- Respect provider responses.
- Record rate-limit failures.
- Avoid unbounded retry loops.
- Avoid repeated requests that do not advance the investigation.
- Report provider failure clearly.

The application must not assume a fixed provider quota.

## 17.5 Future Distributed Rate Limiting

If TrustTrace becomes a multi-user server deployment, introduce user-level and tenant-level request limits as part of the authentication and backend architecture.

A distributed rate limiter is not required for the local MVP.

---

# 18. Required Environment Variables

All runtime configuration must be centralized in the application settings module.

| Variable | Required | Default | Description |
|---|---|---|---|
| `APP_ENV` | No | development | Application environment |
| `TRUSTTRACE_DB_PATH` | No | data/trusttrace.db | SQLite database location |
| `TRUSTTRACE_LLM_PROVIDER` | No | mock | Provider selection |
| `GEMINI_API_KEY` | Gemini mode only | Unset | Gemini API credential |
| `GEMINI_MODEL` | Gemini mode | Explicit configuration | Selected model identifier |
| `TRUSTTRACE_MAX_TOOL_CALLS` | No | 6 | Maximum tool calls per investigation |
| `TRUSTTRACE_MAX_REPLANS` | No | 1 | Maximum replanning attempts |
| `TRUSTTRACE_MAX_TOOL_RETRIES` | No | 1 | Maximum retries per failed tool |
| `TRUSTTRACE_MAX_CONCURRENT_RUNS` | No | 1 | Maximum simultaneous investigations |
| `TRUSTTRACE_LOG_LEVEL` | No | INFO | Logging verbosity |
| `TRUSTTRACE_REPORT_DIR` | No | reports/evaluations | Evaluation report directory |
| `TRUSTTRACE_HOST` | No | 127.0.0.1 | Application bind address |

## 18.1 Configuration Validation

At startup:

- Validate provider name.
- Validate numeric limits.
- Validate database path.
- Validate report directory.
- Validate API credentials when Gemini mode is selected.
- Reject unsupported configuration values.

## 18.2 Secret Handling

Never:

- Commit `.env`.
- Place API keys in Streamlit configuration exposed to users.
- Include secrets in browser responses.
- Store API credentials in SQLite.
- Log raw provider authorization headers.

Mock mode must work without `GEMINI_API_KEY`.

---

# 19. Data Privacy and Information Boundaries

## 19.1 Synthetic Data Only

The MVP must use synthetic enterprise data.

No real enterprise financial information should be submitted to Gemini through this application.

## 19.2 Data Minimization

Only send necessary records to the provider.

For example, report generation should not receive unrelated vendor records or previous investigations.

## 19.3 Evidence Privacy

Evidence retrieval must be scoped to the correct run.

A service must reject requests that combine an evidence ID from one investigation with another investigation's run ID.

## 19.4 Output Validation

Generated reports must be checked for:

- Valid evidence references.
- Valid source identifiers.
- Supported dispositions.
- Correct associated run ID.
- No fabricated business records.
- No unsupported claims presented as verified findings.

## 19.5 Audit Privacy

Audit records must not contain:

- API keys.
- Environment secrets.
- Database credentials.
- Unnecessary personal information.
- Full external provider credentials or headers.

Tool input and output summaries must contain only the information necessary for traceability.

---

# 20. Failure Handling and Recovery

## 20.1 Investigation Failure

When investigation execution fails:

1. Persist the failure event.
2. Preserve the latest valid graph checkpoint.
3. Update the investigation status.
4. Record a safe error message.
5. Determine whether resumption is possible.
6. Expose recovery information through the Investigation Service.

## 20.2 Approval Failure

When approval processing fails:

- Preserve the approval record.
- Distinguish approval from execution status.
- Prevent duplicate case-note creation.
- Record the failure.
- Never display success without confirmed execution.

## 20.3 Evaluation Failure

When an evaluation scenario fails:

- Record the scenario outcome.
- Preserve completed scenario results.
- Continue only when the failure does not compromise the suite's integrity.
- Mark the overall evaluation accurately.
- Generate a report showing incomplete or failed execution.

## 20.4 Database Failure

When database operations fail:

- Stop the affected operation.
- Roll back incomplete transactions.
- Preserve diagnostic logs.
- Avoid displaying fabricated results.
- Attempt recovery only through explicit supported logic.

## 20.5 Checkpoint Failure

When an investigation cannot restore its checkpoint:

- Do not silently initialize a fresh agent state.
- Mark the run as requiring recovery.
- Retain application audit records.
- Do not repeat completed consequential actions.

---

# 21. API Testing Strategy

Every API contract must be tested independently of Streamlit.

## 21.1 Service Unit Tests

Required tests:

- Investigation creation.
- Investigation retrieval.
- Investigation status updates.
- Evidence retrieval.
- Tool event retrieval.
- Report generation.
- Approval creation.
- Approval rejection.
- Approval execution.
- Evaluation execution.
- Evaluation result retrieval.

## 21.2 Authorization Tests

Verify:

- Investigator cannot approve case notes.
- Reviewer can approve permitted case notes.
- Administrator can perform administrative operations.
- Invalid role values are rejected.
- UI visibility does not bypass service authorization.
- A model-generated tool request cannot authorize itself.

## 21.3 Validation Tests

Verify:

- Invalid invoice IDs.
- Invalid run IDs.
- Missing required fields.
- Invalid status filters.
- Invalid pagination.
- Invalid JSON.
- Invalid monetary values.
- Unsupported tool names.
- Invalid approval payloads.

## 21.4 Integration Tests

Verify:

- Service-to-repository operations.
- Service-to-LangGraph execution.
- Checkpoint persistence.
- Investigation resumption.
- Tool event recording.
- Approval interruption and resumption.
- Case-note idempotency.
- Evaluation result persistence.
- Report export.

## 21.5 External Provider Tests

Gemini integration tests must be optional.

Use mocked provider responses for standard automated tests.

When real-model tests are enabled, validate:

- Provider connectivity.
- Structured output validity.
- Timeout handling.
- Error translation.
- Model metadata recording.
- Secret handling.

Do not make the standard test suite dependent on a live external API.

---

# 22. Future REST API Mapping

A standalone HTTP API is outside MVP scope.

If a separate frontend or external integration is introduced, the following routes are the recommended mapping of existing internal service operations.

These routes are a future contract proposal, not endpoints that must be implemented in the current application.

All future routes must require server-side authentication and authorization.

## 22.1 Investigations

| Method | Route | Purpose |
|---|---|---|
| POST | `/api/v1/investigations` | Create investigation |
| POST | `/api/v1/investigations/{run_id}/execute` | Execute investigation |
| POST | `/api/v1/investigations/{run_id}/resume` | Resume investigation |
| GET | `/api/v1/investigations` | List investigations |
| GET | `/api/v1/investigations/{run_id}` | Retrieve investigation |
| GET | `/api/v1/investigations/{run_id}/status` | Retrieve execution status |
| GET | `/api/v1/investigations/{run_id}/report` | Retrieve final report |
| GET | `/api/v1/investigations/{run_id}/evidence` | List evidence |
| GET | `/api/v1/investigations/{run_id}/tool-events` | List tool events |

## 22.2 Approvals

| Method | Route | Purpose |
|---|---|---|
| GET | `/api/v1/approvals` | List pending approvals |
| GET | `/api/v1/approvals/{approval_id}` | Retrieve approval |
| POST | `/api/v1/approvals/{approval_id}/approve` | Approve action |
| POST | `/api/v1/approvals/{approval_id}/reject` | Reject action |

## 22.3 Case Notes

| Method | Route | Purpose |
|---|---|---|
| GET | `/api/v1/cases/{case_id}/notes` | Retrieve case notes |

Case-note creation must not be exposed as an unrestricted general-purpose endpoint.

It must remain accessible only through a validated approval execution path.

## 22.4 Evaluations

| Method | Route | Purpose |
|---|---|---|
| GET | `/api/v1/evaluation-suites` | List suites |
| POST | `/api/v1/evaluation-runs` | Start evaluation |
| GET | `/api/v1/evaluation-runs` | List evaluation runs |
| GET | `/api/v1/evaluation-runs/{evaluation_run_id}` | Retrieve evaluation run |
| GET | `/api/v1/evaluation-runs/{evaluation_run_id}/results` | List scenario results |
| GET | `/api/v1/evaluation-runs/{evaluation_run_id}/results/{result_id}` | Retrieve scenario detail |
| GET | `/api/v1/evaluation-runs/{evaluation_run_id}/report` | Export evaluation report |

## 22.5 Future HTTP Conventions

If these routes are implemented:

- Use JSON request and response bodies.
- Use standard HTTP status codes.
- Version endpoints through `/api/v1`.
- Validate all request payloads.
- Authenticate every protected request.
- Enforce authorization server-side.
- Use idempotency keys for consequential operations.
- Paginate collection endpoints.
- Use explicit error response structures.
- Never expose secrets in frontend code.

Suggested HTTP status mapping:

| Status | Meaning |
|---|---|
| 200 | Successful retrieval or operation |
| 201 | Resource created |
| 202 | Operation accepted but still processing |
| 400 | Invalid request |
| 401 | Authentication required |
| 403 | Permission denied |
| 404 | Resource not found |
| 409 | Conflict or invalid current state |
| 422 | Schema or business validation failure |
| 429 | Rate limit exceeded |
| 500 | Unexpected internal error |
| 502 | External provider failure |
| 503 | Required service unavailable |
| 504 | External operation timeout |

Do not implement this REST layer during the MVP unless the architecture is deliberately revised.

---

# 23. Definition of Done

The API implementation is complete when:

## Internal Service APIs

- [ ] Investigation Service supports create, execute, resume and retrieve operations.
- [ ] Evidence Service supports scoped retrieval.
- [ ] Audit Service supports chronological tool-event retrieval.
- [ ] Approval Service supports pending review, approval and rejection.
- [ ] Case-note creation is approval-gated.
- [ ] Evaluation Service supports suite execution and result retrieval.
- [ ] Report Service supports investigation and evaluation exports.

## Authorization

- [ ] All protected operations validate application roles.
- [ ] Backend authorization is enforced.
- [ ] Model output cannot grant permissions.
- [ ] Approval requests are bound to their exact actions.
- [ ] Duplicate actions are rejected.

## Validation and Errors

- [ ] Internal requests use typed schemas.
- [ ] Responses use consistent structures.
- [ ] Error codes are stable and documented.
- [ ] Invalid requests fail before execution.
- [ ] Partial execution is reported accurately.
- [ ] Provider failures are distinguishable from application failures.

## External Integration

- [ ] Gemini is accessed through a provider adapter.
- [ ] Mock mode works without credentials.
- [ ] Structured responses are validated.
- [ ] Secrets remain server-side.
- [ ] Provider failures do not produce fabricated results.
- [ ] Real-model evaluation is distinguishable from mock evaluation.

## Reliability

- [ ] Investigation execution limits are enforced.
- [ ] Checkpoints support resumption.
- [ ] Evidence and tool events are scoped by run ID.
- [ ] Evaluation outcomes are persisted.
- [ ] Approval execution is idempotent.
- [ ] Failure states are recoverable where supported.

---

# 24. Final API Architecture Principle

TrustTrace uses typed internal service APIs as its primary application communication mechanism.

Streamlit captures user intent and displays application state. Application services coordinate operations. Domain services enforce business rules. LangGraph manages agent execution. Registered tools expose controlled data access. Repositories manage persistence. The Gemini adapter provides model capabilities without granting the model direct application authority.

The MVP deliberately avoids a separate REST backend, external webhooks and unnecessary integration infrastructure.

**The central API principle is: every operation must have a defined contract, a validated input, an authorized execution path, an explicit outcome and an auditable result.**