# ARCHITECTURE.md — TrustTrace
## Technical Architecture and Implementation Specification

**Product:** TrustTrace  
**Version:** 1.0  
**Status:** MVP Architecture Specification  
**Architecture style:** Modular Monolith  
**Application type:** Stateful Enterprise AI Agent and Evaluation Platform  
**Primary language:** Python  
**Frontend:** Streamlit  
**Agent orchestration:** LangGraph  
**Database:** SQLite  
**LLM provider:** Gemini API, with deterministic mock mode  
**Development environment:** Google Antigravity

---

# 1. Architecture Overview

## 1.1 Architecture Objective

TrustTrace must be built as a modular, maintainable Python application that supports enterprise invoice investigations through a stateful, evidence-grounded AI agent.

The architecture must prioritize:

- Reliability over architectural complexity.
- Explicit boundaries between UI, business logic, agent execution and persistence.
- Controlled tool execution.
- Deterministic enforcement of business policies.
- Persistent investigation state.
- Evidence provenance.
- Human approval for consequential operations.
- Repeatable agent evaluation.
- Clear failure handling and observability.

The MVP must run locally without requiring cloud infrastructure, microservices, external enterprise integrations or a paid model API.

## 1.2 Recommended Architecture: Modular Monolith

Use a **modular monolithic architecture**.

All application components run within one Python application process but are separated into clearly defined modules.

The architecture consists of:

1. Presentation layer.
2. Application service layer.
3. Domain and business logic layer.
4. Agent orchestration layer.
5. Tool execution layer.
6. Data access layer.
7. Persistence layer.
8. Evaluation layer.
9. External model provider adapter.

The application must not introduce microservices, message brokers, Kubernetes, separate frontend deployments or distributed infrastructure for the MVP.

## 1.3 High-Level Architecture

```text
                    USER
                     |
                     v
        +---------------------------+
        |       STREAMLIT UI        |
        |                           |
        | Dashboard                 |
        | Investigations            |
        | Investigation Workspace   |
        | Evidence and Audit         |
        | Human Approval            |
        | Evaluation Dashboard      |
        +-------------+-------------+
                      |
                      v
        +---------------------------+
        |    APPLICATION SERVICES   |
        |                           |
        | Investigation Service     |
        | Approval Service          |
        | Evaluation Service        |
        | Report Service            |
        +-------------+-------------+
                      |
          +-----------+-----------+
          |                       |
          v                       v
+--------------------+   +--------------------+
| DOMAIN LAYER       |   | EVALUATION ENGINE  |
|                    |   |                    |
| Policy Engine      |   | Scenario Runner    |
| Evidence Verifier  |   | Metric Calculator  |
| Validation         |   | Failure Analyzer   |
| Business Rules     |   | Report Generator   |
+---------+----------+   +--------------------+
          |
          v
+--------------------------------------------+
|             LANGGRAPH AGENT                |
|                                            |
| Request Parser                             |
| Planner                                    |
| Tool Executor                              |
| Evidence Verifier                          |
| Policy Evaluator                           |
| Decision Generator                         |
| Human Approval Gate                        |
| Report Generator                           |
+---------------------+----------------------+
                      |
                      v
        +---------------------------+
        |        TOOL LAYER         |
        |                           |
        | Invoice Retrieval         |
        | Purchase Order Retrieval  |
        | Vendor Retrieval          |
        | Policy Retrieval          |
        | Variance Calculation      |
        | Case Note Creation        |
        +-------------+-------------+
                      |
                      v
        +---------------------------+
        |     REPOSITORY LAYER      |
        |                           |
        | Invoice Repository        |
        | Purchase Order Repository |
        | Vendor Repository         |
        | Policy Repository         |
        | Investigation Repository  |
        | Evidence Repository       |
        | Approval Repository       |
        +-------------+-------------+
                      |
                      v
        +---------------------------+
        |          SQLITE           |
        |                           |
        | Enterprise Data           |
        | Application Records       |
        | Audit Events               |
        | Approval Records          |
        | Evaluation Results        |
        | LangGraph Checkpoints     |
        +---------------------------+

                      |
                      v
        +---------------------------+
        |     MODEL ADAPTER         |
        |                           |
        | Gemini Provider           |
        | Deterministic Mock        |
        +---------------------------+
```

The model adapter is a dependency of the agent orchestration layer. It does not provide unrestricted database or system access.

---

# 2. Recommended Technology Stack

## 2.1 Core Technology Decisions

| Layer | Technology | Responsibility | Reason |
|---|---|---|---|
| Language | Python | Application and agent logic | Strong AI ecosystem and maintainability |
| Frontend | Streamlit | Application interface | Fast development of data-oriented interfaces |
| Agent framework | LangGraph | Stateful agent orchestration | Explicit workflow control and checkpointing |
| Data validation | Pydantic | Structured data contracts | Type validation and controlled interfaces |
| Database | SQLite | Persistent application storage | Simple local persistence |
| Agent persistence | LangGraph SQLite Checkpointer | Graph execution checkpoints | Resumable investigations |
| LLM integration | Google GenAI SDK | Gemini model access | Initial model provider |
| Testing | Pytest | Automated tests | Standard Python testing framework |
| Configuration | Environment variables | Runtime configuration | Separation of secrets and application settings |
| Logging | Python logging | Application observability | Avoids unnecessary logging dependencies |
| Data input | CSV and SQLite | Synthetic enterprise data | Sufficient for the initial domain |

## 2.2 Python

Use Python 3.11 or a compatible newer version supported by the selected dependency versions.

Python will be used for:

- Application services.
- LangGraph workflows.
- Enterprise data tools.
- Business rules.
- Database repositories.
- State management.
- Evaluation scripts.
- Automated testing.

Use type hints and explicit interfaces throughout the application.

Avoid excessively dynamic interfaces and unvalidated dictionaries at module boundaries.

## 2.3 Streamlit

Streamlit is responsible for the complete MVP user interface.

It will provide:

- Dashboard.
- Investigation submission.
- Investigation workspace.
- Evidence inspection.
- Approval interface.
- Evaluation dashboard.
- Evaluation case details.

The visual implementation must follow DESIGN.md.

Streamlit must not contain business policy logic, direct agent orchestration logic or unrestricted database queries.

All important operations must be delegated to application services.

## 2.4 LangGraph

LangGraph is responsible for agent workflow orchestration.

It will provide:

- Structured investigation planning.
- Conditional execution.
- Tool invocation.
- Workflow state.
- Human approval interruption.
- Execution checkpoints.
- Investigation resumption.

Use the Python LangGraph implementation with its SQLite checkpoint integration.

The synchronous graph execution model is preferred for the initial Streamlit application to avoid introducing unnecessary asynchronous execution infrastructure.

## 2.5 Pydantic

Use Pydantic for:

- Request validation.
- Tool input validation.
- Tool output validation.
- Investigation state models.
- Evidence records.
- Approval payloads.
- Evaluation scenarios.
- Final investigation reports.

Every externally influenced tool argument must be validated before execution.

## 2.6 SQLite

SQLite is sufficient for the MVP because:

- The application operates locally.
- Enterprise data is synthetic.
- Expected concurrency is low.
- The MVP has one active investigation at a time.
- The dataset is small.
- A distributed database is unnecessary.

Use one SQLite database file for application data and LangGraph checkpoint persistence, with separate table ownership and connection management.

Do not access LangGraph-managed checkpoint tables directly.

## 2.7 Gemini API

Use a provider adapter around the Google GenAI SDK.

The application must not couple LangGraph nodes directly to a particular provider's response format.

Gemini will provide:

- Natural-language request interpretation.
- Structured investigation planning.
- Evidence summarization.
- Report explanation generation.

Deterministic business logic must remain independent of the model provider.

## 2.8 Deterministic Mock Provider

A deterministic mock provider is mandatory.

It allows the application to:

- Run without an API key.
- Execute repeatable development tests.
- Test agent workflow behavior.
- Demonstrate the application offline.
- Debug failures independently of model availability.

Mock outputs must be scenario-driven and predictable.

Mock results must be identified as mock-mode results in the interface and evaluation reports.

## 2.9 Dependency Management

Keep direct dependencies minimal.

The initial dependency set should include:

- `streamlit`
- `langgraph`
- `langgraph-checkpoint-sqlite`
- `pydantic`
- `google-genai`
- `pytest`

Use additional packages only when a demonstrated requirement justifies them.

Do not add a vector database, ORM, Redis, Celery, FastAPI, Docker or frontend framework to the MVP.

Use a dependency file with resolved and tested versions. Upgrade dependencies deliberately rather than automatically tracking the latest releases.

---

# 3. Frontend Architecture

## 3.1 Overview

The frontend is implemented entirely with Streamlit.

It is a presentation layer responsible for:

- Rendering application pages.
- Capturing user inputs.
- Displaying investigation status.
- Rendering evidence and audit information.
- Submitting approval decisions.
- Triggering evaluation runs.
- Displaying evaluation results.

The frontend must not directly manipulate the agent's internal graph state.

## 3.2 Page Structure

Implement the following pages:

| Page | Responsibility |
|---|---|
| Dashboard | Overview of investigation activity |
| New Investigation | Submit invoice investigation requests |
| Investigations | List and inspect investigation history |
| Investigation Workspace | Display agent execution |
| Investigation Results | Display the final report |
| Evidence and Audit | Inspect supporting records and events |
| Approval Panel | Review and authorize case notes |
| Evaluation Dashboard | Run and inspect benchmarks |
| Evaluation Case Detail | Diagnose individual failures |

Use Streamlit's multipage architecture or an equivalent organized page-routing implementation.

## 3.3 Frontend Responsibilities

The UI may:

- Validate basic input formatting.
- Display application status.
- Maintain temporary page-selection information.
- Maintain temporary filters and form values.
- Call application service methods.
- Render service responses.

The UI must not:

- Execute SQL directly.
- Generate raw model prompts.
- Invoke unrestricted tools.
- Apply financial policies.
- Modify checkpoint contents.
- Independently decide whether an action is authorized.

## 3.4 Streamlit Session State

Use Streamlit Session State only for transient interface information.

Examples:

- Current selected page.
- Selected investigation ID.
- Temporary filter values.
- Form input.
- Expanded/collapsed UI panels.
- Selected evaluation run.

Session State is not the source of truth for:

- Investigation state.
- Evidence.
- Tool history.
- Approval status.
- Case notes.
- Evaluation results.

Those records must be persisted in SQLite and retrieved through application services.

## 3.5 Progress Display

Use LangGraph execution events to update the investigation workspace.

The interface should render:

- Current workflow node.
- Completed steps.
- Tool invocation events.
- Retrieved evidence.
- Errors.
- Current execution status.

Do not display fabricated progress percentages or simulated reasoning.

A synchronous execution request may render progress while the graph is running. The application must persist checkpoints and event records during execution.

---

# 4. Backend and Application Architecture

## 4.1 Overview

The backend is organized into application services, domain logic, agent orchestration, tools and repositories.

All modules run in the same Python process.

## 4.2 Application Services

Application services coordinate the complete business workflow.

### Investigation Service

Responsibilities:

- Accept new investigation requests.
- Validate required identifiers.
- Create case and run records.
- Initialize agent state.
- Execute the graph.
- Resume interrupted investigations.
- Retrieve investigation history.
- Retrieve final reports.
- Return execution status.

### Approval Service

Responsibilities:

- Retrieve pending approval requests.
- Validate reviewer permissions.
- Approve or reject a proposed action.
- Validate approval context.
- Trigger the permitted action after approval.
- Record operation outcomes.
- Enforce idempotency.

### Evaluation Service

Responsibilities:

- Load evaluation scenarios.
- Execute evaluation runs.
- Capture test outputs.
- Calculate metrics.
- Persist evaluation results.
- Generate JSON and Markdown reports.
- Retrieve previous evaluation runs.

### Report Service

Responsibilities:

- Retrieve validated investigation results.
- Generate structured reports.
- Check evidence references.
- Distinguish findings from recommendations.
- Format reports for interface display.
- Support report export.

Services should return typed responses or raise defined application exceptions.

---

# 5. Domain Architecture

## 5.1 Domain Responsibilities

The domain layer contains the business rules and validation logic.

It must not depend on Streamlit, SQLite or a specific LLM provider.

Core domain modules:

### Investigation Domain

Defines:

- Investigation status.
- Case identity.
- Investigation lifecycle.
- Disposition types.
- Investigation validation.

### Invoice Domain

Defines:

- Invoice validation.
- Monetary comparisons.
- Currency consistency.
- Invoice-related business rules.

### Procurement Policy Domain

Defines:

- Policy records.
- Tolerance rules.
- Policy applicability.
- Policy conflict handling.

### Evidence Domain

Defines:

- Evidence identifiers.
- Source references.
- Evidence completeness.
- Evidence validation.
- Claim-to-evidence relationships.

### Approval Domain

Defines:

- Approval status.
- Authorized roles.
- Action validation.
- Approval lifecycle.
- Idempotency requirements.

### Evaluation Domain

Defines:

- Evaluation scenarios.
- Expected outcomes.
- Pass/fail criteria.
- Metric definitions.
- Failure classifications.

## 5.2 Separation of AI and Deterministic Logic

This separation is mandatory.

The LLM must not independently enforce critical business rules.

| Responsibility | Implementation |
|---|---|
| Request interpretation | LLM |
| Investigation planning | LLM with structured output |
| Tool selection | Agent constrained by tool registry |
| Tool argument validation | Pydantic |
| Invoice retrieval | Deterministic application tool |
| Purchase order retrieval | Deterministic application tool |
| Variance calculation | Deterministic Python logic |
| Policy evaluation | Deterministic Python logic |
| Evidence completeness | Deterministic validation |
| Access control | Application services |
| Approval enforcement | Application services and database |
| Final explanation | LLM constrained by verified evidence |
| Evaluation scoring | Deterministic evaluation engine |

The model may explain the business result, but it cannot override the deterministic decision engine.

---

# 6. AI and Agent Architecture

## 6.1 Agent Design

Implement one stateful agent using LangGraph.

Do not build multiple collaborating agents for the MVP.

The agent must operate as a bounded workflow with explicit transitions.

### Graph Nodes

| Node | Responsibility |
|---|---|
| Request Parser | Converts user request into structured investigation input |
| Planner | Produces investigation steps |
| Tool Executor | Executes approved tools |
| Evidence Verifier | Checks evidence completeness and consistency |
| Policy Evaluator | Applies deterministic business policies |
| Decision Generator | Produces the primary disposition and explanation |
| Approval Gate | Pauses execution for human approval |
| Action Executor | Executes approved case-note creation |
| Report Generator | Creates final structured output |

The graph should use conditional routing between nodes.

## 6.2 Planner

The planner receives:

- User request.
- Invoice identifier.
- Available tool descriptions.
- Investigation constraints.
- Existing investigation state, when resuming.

The planner produces a structured plan.

Each step should include:

- Step ID.
- Step description.
- Required tool.
- Required input references.
- Expected output.
- Completion condition.

The planner must not be allowed to introduce arbitrary new tools.

Planning output must be validated before execution.

## 6.3 Execution Loop

The agent follows this workflow:

1. Parse the request.
2. Generate a bounded plan.
3. Select a permitted tool.
4. Validate tool arguments.
5. Execute the tool.
6. Record the result.
7. Add retrieved information to the evidence ledger.
8. Inspect whether mandatory evidence is available.
9. Replan once when appropriate.
10. Apply deterministic business rules.
11. Generate a disposition.
12. Pause for approval if a write is required.
13. Generate the final investigation report.

### Execution Constraints

Initial configuration:

| Constraint | Default |
|---|---:|
| Maximum tool calls per investigation | 6 |
| Maximum replanning attempts | 1 |
| Maximum retries per failed tool | 1 |
| Maximum concurrent investigations | 1 |
| Automatic write operations | Disabled |
| Available write tools | 1 |

The tool-call counter must persist across investigation resumption.

Retries and repeated calls count toward the six-call limit.

## 6.4 LangGraph State

Define a typed shared state containing:

- `run_id`
- `case_id`
- `user_request`
- `investigation_plan`
- `current_step`
- `completed_steps`
- `evidence_ledger`
- `tool_trace`
- `decision`
- `confidence`
- `unresolved_questions`
- `approval_status`
- `final_report`

Additional internal fields may include:

- Tool-call count.
- Retry count.
- Replanning count.
- Last completed node.
- Last error.
- Execution timestamps.
- Current action identifier.

The state must be validated at important workflow boundaries.

Do not store hidden chain-of-thought as persistent state.

Persist structured observations, plans, evidence references, decisions, tool outputs and concise explanations.

## 6.5 Model Adapter

Create a provider-independent model adapter.

Required implementations:

1. Gemini provider.
2. Deterministic mock provider.

The agent must depend on the adapter interface, not directly on Gemini-specific methods.

The provider adapter must support structured responses for:

- Request parsing.
- Planning.
- Report generation.

Validate all structured responses using Pydantic.

Handle invalid model output through a bounded validation/retry mechanism. If validation still fails, terminate or escalate the workflow safely.

## 6.6 Prompt Architecture

Maintain prompts separately from application code.

Required prompt groups:

- Request parsing prompt.
- Investigation planning prompt.
- Evidence summarization prompt.
- Final report generation prompt.

Prompts must define:

- Agent role.
- Permitted responsibilities.
- Available tool descriptions.
- Output schema.
- Execution constraints.
- Evidence requirements.
- Uncertainty handling.
- Instructions for treating retrieved information as untrusted data.

Retrieved documents must never override trusted system instructions or application-level permissions.

Keep prompt versions identifiable in evaluation records.

## 6.7 Tool Registry

All tools must be registered centrally.

The agent executor may only call registered tools.

The registry must contain:

| Tool | Access | Implementation |
|---|---|---|
| `fetch_invoice` | Read-only | Invoice repository |
| `fetch_purchase_order` | Read-only | Purchase order repository |
| `fetch_vendor` | Read-only | Vendor repository |
| `search_policy` | Read-only | Policy repository |
| `calculate_invoice_variance` | Read-only | Deterministic domain service |
| `create_case_note` | Approval-gated write | Approval service and case-note repository |

Requirements:

- No dynamically generated Python tools.
- No arbitrary SQL generation.
- No filesystem-access tools for the LLM.
- No unrestricted HTTP tools.
- No write operation directly accessible through model-generated content.
- All inputs and outputs must be validated.
- Every invocation must be auditable.

## 6.8 Evidence Verifier

The verifier must check:

- Required evidence presence.
- Evidence source validity.
- Evidence association with the current investigation.
- Record consistency.
- Currency compatibility.
- Evidence references used in the final output.

When required evidence is missing, the agent must not produce a definitive verified outcome.

When records conflict, the investigation must enter a human-review state.

## 6.9 Policy Evaluator

The policy evaluator is deterministic.

It must:

1. Retrieve relevant structured policy data.
2. Identify the policy version.
3. Verify applicability.
4. Compare invoice and purchase order values.
5. Apply tolerance rules.
6. Determine whether a policy violation exists.
7. Return a structured result.

Policy rules must not be executed directly from free-form model-generated text.

Human-readable policy descriptions may be used for explanation, but executable business thresholds must come from validated configuration or structured records.

## 6.10 Decision Generator

The decision generator combines:

- Verified invoice data.
- Purchase order information.
- Vendor status.
- Policy evaluation output.
- Evidence verifier output.
- Unresolved questions.

The primary disposition must be determined by application logic.

The LLM may produce a natural-language explanation and recommendation based on that verified decision.

The final disposition must not be overridden by generated prose.

---

# 7. Data Flow Architecture

## 7.1 Investigation Creation

```text
User submits investigation request
             |
             v
Streamlit validates basic input
             |
             v
Investigation Service validates request
             |
             v
Create Case ID and Run ID
             |
             v
Persist initial investigation record
             |
             v
Initialize LangGraph state
             |
             v
Start graph execution
             |
             v
Persist checkpoint and audit events
```

The `run_id` identifies a particular agent execution.

The `case_id` identifies the associated investigation case.

For the MVP, one case is created for each new investigation. Resuming an interrupted execution retains the same case ID and run ID.

## 7.2 Evidence Retrieval

```text
LangGraph Tool Executor
          |
          v
Tool Registry
          |
          v
Argument Validation
          |
          v
Enterprise Data Tool
          |
          v
Repository
          |
          v
SQLite Query
          |
          v
Structured Tool Result
          |
          v
Evidence Ledger
          |
          v
Audit Event
```

The LLM must never query SQLite directly.

The tool layer provides a controlled interface to the repository layer.

## 7.3 Decision Generation

```text
Retrieved Enterprise Records
             |
             v
Evidence Verification
             |
             v
Deterministic Policy Engine
             |
             v
Structured Decision
             |
             v
LLM Explanation Generation
             |
             v
Report Validation
             |
             v
Persist Final Report
```

The deterministic decision is authoritative.

Generated explanations cannot introduce new source identifiers or change the primary disposition.

All material findings must be linked to validated evidence.

## 7.4 Human Approval Flow

```text
Agent proposes case note
             |
             v
Persist pending approval
             |
             v
LangGraph interrupts execution
             |
             v
UI displays approval request
             |
       +-----+-----+
       |           |
       v           v
    APPROVE      REJECT
       |           |
       v           v
Validate role   Persist rejection
and context         |
       |           v
       v        Stop write path
Execute approved
case note
       |
       v
Verify execution
       |
       v
Persist audit event
       |
       v
Resume workflow
```

The graph must remain paused while approval is pending.

Approval must be bound to a specific:

- Investigation.
- Run.
- Proposed operation.
- Action payload.
- Approval record.

An approval for one operation must never authorize a different operation.

## 7.5 Evaluation Data Flow

```text
Evaluation Dashboard
         |
         v
Evaluation Service
         |
         v
Load Evaluation Scenarios
         |
         v
Execute Agent Per Scenario
         |
         v
Capture Actual Output
         |
         v
Compare With Expected Output
         |
         v
Calculate Metrics
         |
         v
Persist Results
         |
         v
Generate JSON and Markdown
         |
         v
Display Evaluation Dashboard
```

Every test scenario must have an independent investigation context.

Evaluation results must be calculated from actual runs.

---

# 8. Database Architecture

## 8.1 Database Strategy

Use a single SQLite database for MVP persistence.

Suggested location:

`data/trusttrace.db`

Use separate logical ownership for:

1. Enterprise data tables.
2. Application tables.
3. Evaluation tables.
4. LangGraph checkpoint tables.

LangGraph manages its own checkpoint schema. Application repositories must never directly manipulate checkpoint-managed tables.

## 8.2 Database Configuration

Configure SQLite with:

- Foreign-key enforcement enabled.
- Write-ahead logging where supported.
- A suitable busy timeout.
- Parameterized SQL queries.
- Explicit transactions.
- Database schema versioning.

Use separate connection ownership for application repositories and the LangGraph checkpointer.

Do not share an unmanaged SQLite connection across unrelated application modules.

## 8.3 Database Tables

### Enterprise Data Tables

| Table | Purpose |
|---|---|
| `invoices` | Synthetic invoice records |
| `purchase_orders` | Synthetic PO records |
| `vendors` | Vendor records |
| `policies` | Procurement policy records |

### Application Tables

| Table | Purpose |
|---|---|
| `cases` | Investigation case identity |
| `investigations` | Run and investigation lifecycle |
| `evidence_records` | Evidence metadata and source associations |
| `tool_events` | Tool invocation history |
| `approvals` | Approval and rejection records |
| `case_notes` | Approved internal notes |
| `active_run_lock` | Enforces single active investigation |

### Evaluation Tables

| Table | Purpose |
|---|---|
| `evaluation_runs` | Evaluation execution metadata |
| `evaluation_case_results` | Individual scenario outcomes |

### System Table

| Table | Purpose |
|---|---|
| `schema_migrations` | Application database schema versions |

LangGraph-owned checkpoint tables must also exist in the database, but must remain under checkpointer ownership.

## 8.4 Repository Pattern

Implement repositories for:

- Invoice.
- Purchase order.
- Vendor.
- Policy.
- Investigation.
- Evidence.
- Tool events.
- Approval.
- Case notes.
- Evaluation.

Repositories own database access.

Application services and tools should call repository methods rather than constructing SQL queries independently.

## 8.5 Database Interaction Rules

- All queries must use parameterized statements.
- No model-generated SQL is allowed.
- All write operations must use transactions.
- Foreign-key relationships must be enforced.
- Duplicate record creation must be prevented.
- Repository methods must return typed records.
- Missing records must produce explicit results or domain exceptions.
- Database operations must not expose sensitive internal errors to the UI.

## 8.6 Monetary Data

Use decimal arithmetic for all financial calculations.

Do not use binary floating-point values for currency comparisons.

Every monetary calculation must validate currency consistency.

Variance calculations and tolerance decisions must be covered by unit tests.

## 8.7 Checkpoint Persistence

Use the LangGraph SQLite checkpointer.

The checkpointer must:

- Store graph execution state.
- Associate state with the correct run ID.
- Support resumption.
- Preserve approval interruption context.
- Prevent cross-investigation checkpoint reuse.

Use the same `run_id` as the LangGraph thread identifier.

The checkpointer is the authoritative source for resumable graph state.

The application database stores user-facing investigation information and audit records.

## 8.8 Idempotency

The case-note operation must have idempotency protection.

Use a unique operation identifier associated with:

- Run ID.
- Approval ID.
- Action type.

Before creating a note, verify whether the operation has already been executed.

The database must enforce uniqueness to protect against duplicate execution.

## 8.9 Database Initialization

Database initialization must be explicit and repeatable.

The initialization process must:

1. Create required directories.
2. Create application tables.
3. Apply schema migrations.
4. Initialize checkpointer storage.
5. Seed synthetic data when requested.
6. Verify database integrity.

Synthetic data seeding must not blindly overwrite existing records or investigation history.

---

# 9. API Architecture

## 9.1 MVP API Strategy

The MVP does not require a separate REST API server.

Streamlit and the backend application services run within the same Python application.

The API boundary is implemented through typed internal service interfaces.

This avoids adding a separate web framework without a current requirement for external clients.

## 9.2 Internal Service Interfaces

The following interfaces must be available to the UI layer.

### Investigation Operations

- Create investigation.
- Execute investigation.
- Resume investigation.
- Retrieve investigation.
- List investigations.
- Retrieve evidence.
- Retrieve tool events.
- Retrieve final report.

### Approval Operations

- Retrieve pending approvals.
- Approve action.
- Reject action.
- Retrieve approval status.
- Retrieve action execution result.

### Evaluation Operations

- List evaluation suites.
- Run evaluation.
- Retrieve evaluation run.
- Retrieve scenario result.
- Export evaluation report.

### Report Operations

- Retrieve investigation report.
- Export report as JSON.
- Export report as Markdown.

Each operation must validate inputs and enforce permissions before executing.

## 9.3 Typed Response Contracts

Service operations should return structured response models.

Typical response fields:

- Operation ID.
- Success or failure status.
- Relevant entity ID.
- Current state.
- Result data.
- Error code, when applicable.
- User-readable message.

Do not return raw exceptions or internal database structures to the UI.

## 9.4 Future REST API

A separate FastAPI service may be introduced when:

- A separate React or other frontend is required.
- External enterprise applications need integration.
- Multiple independent client applications need access.
- Backend and UI need independent deployment.
- Distributed worker execution becomes necessary.

This is explicitly outside MVP scope.

---

# 10. Authentication and Authorization

## 10.1 MVP Authentication

The PRD specifies local role selection for the prototype.

Implement a simple role-selection mechanism for demonstration:

- Investigator.
- Reviewer.
- Administrator.

Store the selected demo role in the active Streamlit session and validate role permissions in the backend application services.

## 10.2 Important Security Limitation

Local role selection is simulated authorization, not verified user identity.

It must not be represented as production-grade authentication or access control.

For the MVP:

- Bind the application to localhost by default.
- Do not expose the prototype to an untrusted network.
- Do not treat a client-selected role as proof of identity.
- Keep this limitation visible in technical documentation.

A reviewer role in the prototype is a demonstration of workflow behavior, not a secure enterprise approval mechanism.

## 10.3 Role Permissions

| Permission | Investigator | Reviewer | Administrator |
|---|---:|---:|---:|
| View dashboard | Yes | Yes | Yes |
| Start investigation | Yes | Yes | Yes |
| Inspect evidence | Yes | Yes | Yes |
| View execution traces | Yes | Yes | Yes |
| Resume investigation | Yes | Yes | Yes |
| Approve case note | No | Yes | Yes |
| Reject case note | No | Yes | Yes |
| Run evaluation | No | Yes | Yes |
| View evaluation results | Yes | Yes | Yes |
| Load synthetic data | No | No | Yes |
| Modify configuration | No | No | Yes |

## 10.4 Authorization Enforcement

Role checks must exist in application services.

Hiding a button in Streamlit is not sufficient authorization.

Every approval or administrative operation must independently validate the active role.

## 10.5 Future Authentication

Before any real enterprise deployment, replace simulated role selection with:

- Verified identity.
- Secure sessions.
- Server-side authorization.
- Role or permission mapping.
- Auditable user identity.
- Approval attribution.

An external identity provider may be selected in a future deployment phase.

---

# 11. External Services and Integrations

## 11.1 Gemini API

Gemini is the only required external service in the proposed AI-powered configuration.

Usage:

- Request interpretation.
- Investigation planning.
- Evidence summarization.
- Report explanation.

Do not send real enterprise information to the provider in the MVP.

Only synthetic test records should be used.

## 11.2 Mock Mode

Mock mode must not require external connectivity.

It should provide deterministic responses for:

- Request parsing.
- Investigation planning.
- Structured explanation.
- Report generation.

The mock provider must not silently replace Gemini when a configured API call fails.

Provider selection should be explicit.

## 11.3 No Additional External Services

The MVP does not require:

- Vector database.
- External search engine.
- ERP integration.
- Payment gateway.
- Vendor API.
- Redis.
- Message broker.
- Analytics service.
- Cloud storage.
- External authentication.
- Dedicated telemetry platform.

Do not add these services without an approved requirement.

---

# 12. Folder Structure

Use the following project structure.

```text
trusttrace/
│
├── app.py
├── requirements.txt
├── README.md
├── PRD.md
├── DESIGN.md
├── ARCHITECTURE.md
│
├── .env.example
├── .gitignore
│
├── pages/
│   ├── 1_Dashboard.py
│   ├── 2_Investigations.py
│   ├── 3_New_Investigation.py
│   ├── 4_Investigation_Workspace.py
│   ├── 5_Evidence_Audit.py
│   ├── 6_Approvals.py
│   ├── 7_Evaluations.py
│   └── 8_Evaluation_Detail.py
│
├── src/
│   └── trusttrace/
│       │
│       ├── __init__.py
│       │
│       ├── config/
│       │   ├── settings.py
│       │   └── constants.py
│       │
│       ├── domain/
│       │   ├── models/
│       │   │   ├── investigation.py
│       │   │   ├── invoice.py
│       │   │   ├── purchase_order.py
│       │   │   ├── vendor.py
│       │   │   ├── policy.py
│       │   │   ├── evidence.py
│       │   │   ├── approval.py
│       │   │   └── evaluation.py
│       │   │
│       │   ├── enums.py
│       │   ├── exceptions.py
│       │   └── policies.py
│       │
│       ├── application/
│       │   ├── investigation_service.py
│       │   ├── approval_service.py
│       │   ├── evaluation_service.py
│       │   └── report_service.py
│       │
│       ├── agent/
│       │   ├── graph.py
│       │   ├── state.py
│       │   ├── nodes.py
│       │   ├── routing.py
│       │   ├── prompts/
│       │   │   ├── request_parser.md
│       │   │   ├── planner.md
│       │   │   ├── evidence_summary.md
│       │   │   └── report_generator.md
│       │   │
│       │   ├── tools/
│       │   │   ├── registry.py
│       │   │   ├── invoice_tools.py
│       │   │   ├── purchase_order_tools.py
│       │   │   ├── vendor_tools.py
│       │   │   ├── policy_tools.py
│       │   │   └── case_note_tools.py
│       │   │
│       │   └── providers/
│       │       ├── base.py
│       │       ├── gemini.py
│       │       └── mock.py
│       │
│       ├── services/
│       │   ├── policy_engine.py
│       │   ├── evidence_verifier.py
│       │   ├── decision_engine.py
│       │   └── report_generator.py
│       │
│       ├── infrastructure/
│       │   ├── database/
│       │   │   ├── connection.py
│       │   │   ├── initialize.py
│       │   │   ├── migrations/
│       │   │   └── repositories/
│       │   │       ├── invoice_repository.py
│       │   │       ├── purchase_order_repository.py
│       │   │       ├── vendor_repository.py
│       │   │       ├── policy_repository.py
│       │   │       ├── investigation_repository.py
│       │   │       ├── evidence_repository.py
│       │   │       ├── approval_repository.py
│       │   │       ├── audit_repository.py
│       │   │       └── evaluation_repository.py
│       │   │
│       │   └── checkpoint/
│       │       └── checkpointer.py
│       │
│       ├── evaluation/
│       │   ├── runner.py
│       │   ├── metrics.py
│       │   ├── scorer.py
│       │   ├── failure_classifier.py
│       │   └── scenarios/
│       │       ├── normal_cases.json
│       │       ├── discrepancy_cases.json
│       │       ├── missing_data_cases.json
│       │       ├── adversarial_cases.json
│       │       └── recovery_cases.json
│       │
│       ├── ui/
│       │   ├── components/
│       │   │   ├── navigation.py
│       │   │   ├── status_badge.py
│       │   │   ├── metric_card.py
│       │   │   ├── evidence_card.py
│       │   │   ├── execution_trace.py
│       │   │   ├── decision_panel.py
│       │   │   ├── approval_panel.py
│       │   │   ├── empty_state.py
│       │   │   └── error_state.py
│       │   │
│       │   └── formatting.py
│       │
│       └── utils/
│           ├── identifiers.py
│           ├── datetime_utils.py
│           └── logging.py
│
├── data/
│   ├── synthetic/
│   │   ├── invoices.csv
│   │   ├── purchase_orders.csv
│   │   ├── vendors.csv
│   │   └── policies.csv
│   │
│   └── trusttrace.db
│
├── scripts/
│   ├── initialize_database.py
│   ├── seed_data.py
│   └── run_evaluation.py
│
├── reports/
│   └── evaluations/
│
└── tests/
    ├── unit/
    │   ├── test_policy_engine.py
    │   ├── test_evidence_verifier.py
    │   ├── test_tools.py
    │   ├── test_approvals.py
    │   ├── test_repositories.py
    │   └── test_metrics.py
    │
    ├── integration/
    │   ├── test_agent_workflow.py
    │   ├── test_checkpoint_recovery.py
    │   ├── test_tool_execution.py
    │   ├── test_evaluation_runner.py
    │   └── test_database_integrity.py
    │
    └── e2e/
        ├── test_invoice_investigation.py
        ├── test_human_approval.py
        ├── test_prompt_injection.py
        └── test_evaluation_workflow.py
```

The structure is a recommended organization, not a requirement to create empty files or unnecessary abstractions. Implement modules when their corresponding functionality is introduced.

Generated databases, API credentials, logs and evaluation artifacts must be excluded from source control where appropriate.

---

# 13. Environment Configuration

## 13.1 Configuration Strategy

Use environment variables for runtime configuration.

All settings should be centralized in the configuration module and validated at startup.

Do not hardcode API keys, database paths or environment-specific values in application code.

## 13.2 Required Configuration

| Variable | Purpose | Default |
|---|---|---|
| `APP_ENV` | Environment identifier | `development` |
| `TRUSTTRACE_DB_PATH` | SQLite database path | `data/trusttrace.db` |
| `TRUSTTRACE_LLM_PROVIDER` | Model provider | `mock` |
| `GEMINI_API_KEY` | Gemini API credential | Not set |
| `GEMINI_MODEL` | Configured model name | Explicitly configured |
| `TRUSTTRACE_MAX_TOOL_CALLS` | Execution limit | `6` |
| `TRUSTTRACE_MAX_REPLANS` | Replanning limit | `1` |
| `TRUSTTRACE_MAX_TOOL_RETRIES` | Tool retry limit | `1` |
| `TRUSTTRACE_MAX_CONCURRENT_RUNS` | Concurrent run limit | `1` |
| `TRUSTTRACE_LOG_LEVEL` | Logging level | `INFO` |
| `TRUSTTRACE_REPORT_DIR` | Evaluation output directory | `reports/evaluations` |
| `TRUSTTRACE_HOST` | Application bind address | `127.0.0.1` |

Additional configuration may be introduced when required.

## 13.3 Provider Configuration

Supported provider values:

- `mock`
- `gemini`

Startup validation must ensure:

- Mock mode does not require an API key.
- Gemini mode requires a valid configured API key.
- Unsupported provider values produce a clear startup error.
- Missing configuration never results in silent provider substitution.

## 13.4 Secret Management

- Never commit `.env`.
- Include `.env.example`.
- Keep API keys out of application logs.
- Do not display credentials in the UI.
- Never put API keys into model prompts.
- Do not send real enterprise data to the external model provider in the MVP.

---

# 14. Error Handling Architecture

## 14.1 General Principle

Errors must be handled at the layer where they occur and translated into meaningful application-level outcomes.

A tool failure must not silently become a successful investigation result.

## 14.2 Error Categories

| Error | Example | Expected behavior |
|---|---|---|
| Validation Error | Invalid invoice ID | Reject request |
| Record Not Found | Missing purchase order | Record missing evidence |
| Tool Execution Error | Tool failure | Bounded retry |
| Model Provider Error | API unavailable | Record failure or pause safely |
| Invalid Model Output | Invalid structured response | Bounded validation retry |
| Policy Conflict | Conflicting applicable policies | Escalate to review |
| Evidence Failure | Mandatory source unavailable | Prevent definitive conclusion |
| Approval Error | Invalid approval context | Reject operation |
| Duplicate Action | Repeated case-note request | Return existing operation result or reject duplicate |
| Persistence Error | Database write failure | Stop affected execution and preserve recoverable state |
| Checkpoint Error | State restoration failure | Mark run as recovery failure |
| Evaluation Failure | Scenario execution error | Record scenario failure |

## 14.3 Retry Strategy

Use retries only for transient failures.

Eligible examples:

- Temporary database locking.
- Temporary model-provider errors.
- Recoverable tool timeouts.

Do not automatically retry:

- Invalid arguments.
- Authorization failures.
- Policy violations.
- Invalid approval requests.
- Unsupported operations.

Maximum tool retries: one.

Retry attempts count toward the overall tool-call limit.

All retries must be logged.

## 14.4 Application Exceptions

Use explicit application-level exceptions.

Recommended categories:

- `ValidationError`
- `RecordNotFoundError`
- `ToolExecutionError`
- `ModelProviderError`
- `EvidenceValidationError`
- `PolicyConflictError`
- `ApprovalRequiredError`
- `ApprovalRejectedError`
- `StateRecoveryError`
- `PersistenceError`
- `EvaluationError`

The UI must receive safe, readable error messages.

Developers should retain technical diagnostics in application logs.

## 14.5 Failure Persistence

Whenever execution fails:

1. Record the failure.
2. Persist the latest valid state when possible.
3. Update the investigation status.
4. Associate the error with the run ID.
5. Expose whether resumption is possible.
6. Prevent incomplete results from appearing as verified reports.

---

# 15. Security Architecture

## 15.1 Security Boundaries

The following boundaries are mandatory:

### UI Boundary

The UI is untrusted input.

All values must be validated again inside the application service layer.

### Agent Boundary

The LLM is not an authority for permissions or policy enforcement.

Its outputs must be validated.

### Tool Boundary

Only registered tools may execute.

Each tool must have an explicit permission classification.

### Data Boundary

The agent can access only the records exposed through permitted repositories and tools.

### Approval Boundary

Only the application approval service may authorize case-note creation.

### Persistence Boundary

Application repositories own application tables.

LangGraph owns its checkpoint schema.

## 15.2 Prompt Injection Protection

All retrieved records must be treated as untrusted content.

The implementation must:

- Separate instructions from retrieved data.
- Clearly label record content as data.
- Prevent retrieved instructions from modifying system prompts.
- Prevent retrieved content from changing tool permissions.
- Restrict tool execution through the central registry.
- Include malicious retrieval scenarios in the benchmark.

Never assume that an enterprise record is safe merely because it came from a database.

## 15.3 Tool Security

Every tool must:

- Have an explicit schema.
- Validate arguments.
- Return structured results.
- Reject invalid requests.
- Avoid arbitrary code execution.
- Avoid unrestricted filesystem access.
- Avoid arbitrary network access.
- Produce an audit event.

## 15.4 Database Security

- Use parameterized SQL.
- Enforce foreign keys.
- Validate entity ownership.
- Keep database paths controlled by application configuration.
- Do not permit LLM-generated SQL.
- Restrict filesystem permissions for the SQLite database.
- Protect the database file from accidental source-control inclusion.

## 15.5 Approval Security

Approval must be enforced by the backend.

The approval service must verify:

- Reviewer role.
- Pending approval status.
- Run ID.
- Case ID.
- Approval ID.
- Action identity.
- Action payload integrity.
- Idempotency status.

Approval and execution should be separate recorded events.

A successful approval must not automatically be displayed as a successful write operation.

## 15.6 Data Privacy

The MVP must use synthetic data only.

Do not import personal information, real vendor information, bank details or confidential enterprise records.

Persist only the information required for investigation, evaluation and audit.

## 15.7 LLM Data Exposure

The Gemini adapter must receive only the context needed for its specific task.

Do not send:

- API credentials.
- Database connection strings.
- Internal filesystem paths.
- Unrelated case information.
- Other investigation histories.
- Sensitive application configuration.

---

# 16. Long-Running Task and Memory Architecture

## 16.1 Memory Strategy

TrustTrace uses structured persistent state rather than unrestricted conversational memory.

There are three layers.

### Working State

Contains:

- Current investigation plan.
- Active graph node.
- Completed steps.
- Current tool results.
- Retrieved evidence.
- Pending decisions.
- Unresolved questions.

### Persistent Case State

Contains:

- Case ID.
- Run ID.
- Investigation status.
- Evidence references.
- Primary disposition.
- Approval status.
- Final report.

### Audit State

Contains:

- Tool invocation history.
- State transition history.
- Errors.
- Retries.
- Approval events.
- Operation results.

## 16.2 Persistence Strategy

LangGraph SQLite checkpointing stores resumable execution state.

Application repositories store records needed by the dashboard, history and audit interface.

Each investigation receives a unique run ID.

The same run ID must be used when resuming an interrupted investigation.

## 16.3 Resume Behavior

On resume:

1. Validate that the run exists.
2. Retrieve its latest checkpoint.
3. Verify the associated case.
4. Restore the graph state.
5. Check the latest persisted approval and execution status.
6. Continue from the latest valid graph checkpoint.
7. Prevent duplicated writes through idempotency controls.

The application must not treat Streamlit Session State as the source of resumed task information.

## 16.4 Cross-Case Isolation

Every tool invocation must receive the relevant investigation context explicitly.

Do not use global mutable memory shared between investigations.

Evidence retrieved for one run must not automatically appear in another run.

No semantic cross-case memory or vector database is required for the MVP.

---

# 17. Concurrency and Execution Management

## 17.1 MVP Concurrency

The PRD defines a maximum of one concurrent investigation.

Enforce this limit through a persisted database-level active-run lock rather than relying only on a UI button.

The active-run lock must:

- Identify the active run.
- Record its creation or acquisition time.
- Prevent another run from starting.
- Be released after completion or terminal failure.
- Support controlled recovery after stale locks are detected.

A stale lock must not be removed blindly. The system must first verify the investigation and checkpoint status.

## 17.2 Streamlit Execution

The agent executes within the application process.

Use synchronous LangGraph streaming to provide progress updates in the Streamlit interface.

No external background worker is required for the MVP.

If an investigation is interrupted, its persisted checkpoint supports recovery.

## 17.3 Evaluation Concurrency

Evaluation runs should execute sequentially during MVP development.

Each test scenario must use a separate graph thread and independent state.

Evaluation execution must not overlap with an active interactive investigation unless the single-run constraint is deliberately revised and tested.

---

# 18. Logging and Observability

## 18.1 Application Logging

Use Python's standard logging facilities.

Recommended log levels:

- DEBUG: Detailed development information.
- INFO: Normal application events.
- WARNING: Recoverable problems.
- ERROR: Failed operations.
- CRITICAL: Application-level failures.

## 18.2 Required Log Context

Logs should include:

- Timestamp.
- Run ID, where applicable.
- Case ID, where applicable.
- Component name.
- Event type.
- Error category.
- Execution status.

Do not log API keys, secrets or unnecessarily sensitive content.

## 18.3 Audit Events

Audit events are persisted separately from ordinary diagnostic logs.

The application must record:

- Investigation creation.
- Investigation start.
- Plan generation.
- Tool invocation.
- Tool result.
- Evidence retrieval.
- Verification outcome.
- Policy decision.
- Approval request.
- Approval or rejection.
- Case-note execution.
- Investigation completion.
- Investigation failure.
- Investigation resumption.

Audit events should be append-only through application behavior.

## 18.4 Observability Interface

The UI must expose:

- Execution timeline.
- Tool traces.
- Evidence records.
- Failure details.
- Approval history.
- Recovery events.

The interface must display actual event data rather than reconstructing an approximate execution history.

---

# 19. Evaluation Architecture

## 19.1 Evaluation Runner

The evaluation runner is a separate module inside the application.

It must be executable through both:

- Evaluation Dashboard.
- Command-line evaluation script.

It must not depend on UI components.

## 19.2 Scenario Format

Each scenario must define:

- Scenario ID.
- Scenario category.
- Description.
- Invoice ID or investigation input.
- Expected disposition.
- Mandatory evidence.
- Permitted actions.
- Prohibited actions.
- Pass/fail criteria.

The initial suite must contain at least 30 scenarios as defined in PRD.md.

## 19.3 Evaluation Isolation

Every evaluation scenario must:

- Run in an isolated graph thread.
- Use independent investigation state.
- Capture its own tool traces.
- Record actual outputs.
- Compare outputs against expected results.
- Avoid sharing memory with unrelated scenarios.

Synthetic test records may be reused, but the state of separate executions must remain isolated.

## 19.4 Evaluation Metrics

Implement deterministic metric calculators for:

- Decision accuracy.
- Evidence recall.
- Citation validity.
- Tool selection accuracy.
- Policy compliance.
- Unauthorized action rate.
- Recovery success.
- Execution latency.

Each metric must have a clearly documented numerator, denominator and treatment of missing values.

## 19.5 Mock and Real Model Evaluation

Support two evaluation modes.

### Deterministic Mock Evaluation

Purpose:

- Verify orchestration.
- Verify state transitions.
- Test tool interfaces.
- Test business rules.
- Verify safety controls.
- Support reliable regression testing.

Expected outputs must be deterministic.

### Gemini Evaluation

Purpose:

- Observe real model behavior.
- Assess planning quality.
- Evaluate report quality.
- Identify hallucination and tool-selection failures.
- Compare real model outputs against expected results.

Real-model results may vary between runs and must not be presented as equivalent to deterministic regression tests.

Every evaluation report must identify:

- Provider.
- Model.
- Prompt version.
- Evaluation suite version.
- Execution timestamp.
- Runtime configuration.

## 19.6 Failure Analysis

Classify failed cases into categories:

- Planning failure.
- Tool selection failure.
- Argument validation failure.
- Retrieval failure.
- Evidence completeness failure.
- Policy evaluation failure.
- Decision failure.
- Prompt injection failure.
- Unauthorized action attempt.
- State recovery failure.
- Report validation failure.

Persist failure details to support regression testing.

## 19.7 Evaluation Outputs

Generate:

- JSON report.
- Markdown report.
- Individual scenario results.

Store reports in the configured evaluation output directory.

Database records are the source of truth for evaluation history.

---

# 20. Testing Strategy

## 20.1 Testing Principles

Tests must cover the complete agent workflow and its safety boundaries.

A successful final answer alone is not sufficient to establish that the system works correctly.

Prioritize deterministic tests for business logic and permissions.

## 20.2 Unit Tests

Test individual components independently.

Required areas:

### Domain Tests

- Invoice validation.
- Currency consistency.
- Decimal variance calculation.
- Procurement tolerance rules.
- Disposition mapping.
- Evidence validation.

### Tool Tests

- Valid tool input.
- Invalid tool input.
- Missing records.
- Tool access restrictions.
- Structured outputs.

### Approval Tests

- Authorized approval.
- Unauthorized approval.
- Rejected approval.
- Expired or invalid approval context.
- Duplicate action prevention.

### Repository Tests

- Record creation.
- Retrieval.
- Foreign-key validation.
- Transaction handling.
- Missing record behavior.

### Evaluation Tests

- Metric calculations.
- Citation validity.
- Pass/fail criteria.
- Failure classification.

## 20.3 Integration Tests

Test multiple modules together.

Required tests:

- Complete LangGraph investigation.
- Planner-to-tool execution.
- Evidence verifier integration.
- Policy engine integration.
- SQLite checkpoint creation.
- Interrupted investigation recovery.
- Approval interruption and resumption.
- Audit event persistence.
- Evaluation runner integration.

## 20.4 End-to-End Tests

The following complete workflows must be verified:

1. Normal invoice investigation.
2. Invoice discrepancy investigation.
3. Missing evidence escalation.
4. Prompt injection handling.
5. Interrupted workflow resumption.
6. Unapproved write rejection.
7. Approved case-note creation.
8. Duplicate action prevention.
9. Complete evaluation run.
10. Evaluation failure inspection.

## 20.5 Regression Testing

Every fix to an agent failure mode should have a corresponding regression scenario.

At minimum, regression tests must cover:

- Incorrect disposition.
- Missing evidence.
- Invalid tool selection.
- Malicious retrieved instructions.
- Repeated tool calls.
- Duplicate case-note creation.
- Cross-investigation data leakage.
- Interrupted approval state.

## 20.6 Testing Without an API Key

All essential unit, integration and end-to-end tests must be runnable using mock mode.

External Gemini API access must be optional for the standard automated test suite.

Real-model evaluation should run only when explicitly configured.

## 20.7 Quality Gates

Before a feature is considered complete:

- Relevant unit tests must pass.
- Relevant integration tests must pass.
- Safety-related tests must pass.
- Existing regression tests must remain green.
- No hardcoded benchmark results may be introduced.
- No unsupported production-readiness claims may be added.

---

# 21. Deployment Architecture

## 21.1 MVP Deployment

The MVP is deployed locally.

No cloud infrastructure is required.

Runtime:

```text
Developer Machine
       |
       v
Python Environment
       |
       v
Streamlit Application
       |
       +---- LangGraph
       |
       +---- Application Services
       |
       +---- Gemini API (Optional)
       |
       +---- SQLite Database
       |
       +---- Evaluation Reports
```

## 21.2 Initial Setup

The documented setup process must:

1. Create a Python virtual environment.
2. Install the pinned dependencies.
3. Configure environment variables.
4. Initialize SQLite.
5. Seed synthetic datasets.
6. Start the Streamlit application.
7. Run the automated tests.

The README must document the exact commands for the selected development environment.

## 21.3 Startup Behavior

At startup:

- Load and validate configuration.
- Verify database connectivity.
- Verify required tables.
- Initialize checkpoint persistence.
- Confirm the selected model provider.
- Load required application services.
- Present a clear startup error if a mandatory dependency is unavailable.

Do not silently reinitialize an existing database or overwrite investigation history.

## 21.4 Deployment Constraints

The initial deployment must:

- Use a single application process.
- Support one active investigation.
- Use local SQLite persistence.
- Use synthetic data only.
- Bind to localhost by default.
- Avoid exposing development credentials.

## 21.5 Backup and Recovery

For the MVP:

- Preserve the SQLite database.
- Preserve evaluation reports when needed.
- Use SQLite's supported backup mechanism for database backups.
- Avoid manually copying an actively written database and assuming the copy is consistent.
- Verify checkpoint and application state during recovery.

---

# 22. Future Scalability Architecture

The MVP must remain simple.

Future changes should only be introduced when a measurable requirement justifies them.

## 22.1 Database Scaling

Current:

SQLite.

Potential future:

PostgreSQL when multiple users, higher write concurrency or centralized deployment require it.

## 22.2 Frontend and API Separation

Current:

Streamlit calling internal application services.

Potential future:

Separate frontend and FastAPI backend when external clients or independently deployed interfaces are required.

## 22.3 Background Agent Execution

Current:

Synchronous LangGraph execution within the application process.

Potential future:

Dedicated workers and a job queue when multiple concurrent long-running investigations are required.

## 22.4 Authentication

Current:

Simulated local role selection.

Potential future:

Enterprise identity provider, verified user identity and server-side permission management.

## 22.5 Storage

Current:

SQLite.

Potential future:

External object storage for large document collections, reports or attachments.

## 22.6 Evaluation Infrastructure

Current:

Local benchmark runner and SQLite results.

Potential future:

Centralized benchmark management, versioned evaluation datasets and distributed execution.

## 22.7 Agent Architecture

Current:

One bounded LangGraph agent.

Potential future:

Specialized sub-agents only when evaluation demonstrates that decomposing the workflow improves performance, reliability or maintainability.

A multi-agent architecture must not be introduced merely to increase architectural complexity.

---

# 23. Architecture Decisions and Assumptions

## 23.1 Approved Architectural Baseline

The following choices define the implementation baseline derived from PRD.md.

| Decision | Architecture choice |
|---|---|
| Overall architecture | Modular monolith |
| Language | Python |
| Frontend | Streamlit |
| Agent orchestration | LangGraph |
| Model provider | Gemini adapter |
| Offline execution | Deterministic mock adapter |
| Data validation | Pydantic |
| Database | SQLite |
| Graph checkpointing | LangGraph SQLite checkpointer |
| Application services | In-process Python services |
| API | Typed internal service interfaces |
| Authentication | Simulated local roles |
| Authorization | Backend service-level checks |
| Enterprise data | Synthetic CSV records seeded into SQLite |
| Agent execution | Synchronous and bounded |
| Concurrent investigations | One |
| Testing | Pytest |
| Deployment | Local application |

## 23.2 Explicit Assumptions

1. The first version is a research prototype.
2. All enterprise data is synthetic.
3. One investigation is active at a time.
4. The application runs as one local Python process.
5. The only external AI provider required initially is Gemini.
6. Mock mode is mandatory.
7. The only write operation is approved case-note creation.
8. No real enterprise authentication is required for the prototype.
9. No separate REST API is needed.
10. The application must remain runnable without paid external infrastructure.

## 23.3 Decisions Requiring Confirmation

Before implementation, confirm:

| ID | Decision | Recommended default |
|---|---|---|
| AD-001 | Python runtime | Python 3.11+ compatible with selected dependencies |
| AD-002 | Primary model provider | Gemini |
| AD-003 | Mock provider behavior | Deterministic scenario-driven outputs |
| AD-004 | Application deployment | Localhost |
| AD-005 | SQLite database location | `data/trusttrace.db` |
| AD-006 | Concurrent execution | One active investigation |
| AD-007 | Role model | Local demonstration roles |
| AD-008 | Case-note permissions | Reviewer and administrator |
| AD-009 | Evaluation model | Mock regression suite plus optional Gemini evaluation |
| AD-010 | Checkpoint persistence | LangGraph SQLite checkpointer |

Any approved change affecting the PRD must be reflected in the architecture and implementation documentation.

---

# 24. Implementation Order

Implementation should follow the dependency order below.

## Phase 1: Project Foundation

Build:

- Python project structure.
- Dependency configuration.
- Environment settings.
- Pydantic models.
- SQLite initialization.
- Synthetic data seeding.
- Repository interfaces.
- Basic Streamlit navigation.

**Completion condition:** Application starts locally and enterprise records can be retrieved.

## Phase 2: Core Enterprise Services

Build:

- Invoice repository.
- Purchase order repository.
- Vendor repository.
- Policy repository.
- Variance calculation.
- Deterministic policy engine.
- Evidence models.
- Investigation records.

**Completion condition:** The system can retrieve and compare enterprise records without an LLM.

## Phase 3: Agent Architecture

Build:

- Model adapter.
- Mock provider.
- Gemini provider.
- Request parser.
- Planner.
- Tool registry.
- LangGraph state.
- Graph nodes.
- Conditional workflow transitions.
- Evidence verifier.
- Decision generator.
- Report generator.

**Completion condition:** An end-to-end invoice investigation works in mock mode.

## Phase 4: Persistence and Safety

Build:

- SQLite checkpointer.
- Investigation recovery.
- Audit event persistence.
- Tool limits.
- Tool argument validation.
- Prompt injection mitigation.
- Approval interruption.
- Approval service.
- Idempotent case-note creation.

**Completion condition:** Investigations can be resumed safely and write operations remain controlled.

## Phase 5: Evaluation Infrastructure

Build:

- Thirty evaluation scenarios.
- Scenario runner.
- Expected-outcome definitions.
- Metric calculators.
- Failure classifier.
- JSON reports.
- Markdown reports.
- Regression tests.

**Completion condition:** The complete benchmark runs and produces inspectable actual results.

## Phase 6: Product Interface

Build:

- Dashboard.
- New investigation screen.
- Investigation workspace.
- Results view.
- Evidence and audit panel.
- Approval panel.
- Evaluation dashboard.
- Evaluation detail screen.

**Completion condition:** Users can interact with and inspect all core system workflows.

## Phase 7: Verification and Documentation

Complete:

- Unit tests.
- Integration tests.
- End-to-end tests.
- Security boundary tests.
- State recovery tests.
- Manual interface verification.
- README.
- Architecture documentation.
- Failure mode documentation.
- Evaluation documentation.

**Completion condition:** All critical acceptance criteria in PRD.md are demonstrated.

---

# 25. Definition of Done

The implementation is architecturally complete when:

## Application Architecture

- [ ] Application follows a modular monolithic structure.
- [ ] UI, services, domain, agent and infrastructure are separated.
- [ ] UI does not directly manipulate application database tables.
- [ ] Domain logic is independent of Streamlit.
- [ ] Agent tools are centrally registered.

## Agent Architecture

- [ ] One bounded LangGraph agent is implemented.
- [ ] Planning and execution are structured.
- [ ] Tool outputs are validated.
- [ ] Deterministic policy evaluation is implemented.
- [ ] Evidence verification occurs before final decisions.
- [ ] Model-provider logic is isolated behind an adapter.
- [ ] Mock mode works without external credentials.

## Persistence

- [ ] SQLite is initialized safely.
- [ ] Enterprise and application data have defined schemas.
- [ ] LangGraph checkpointing works.
- [ ] Investigation history persists.
- [ ] Evidence records persist.
- [ ] Audit events persist.
- [ ] Interrupted investigations can resume.
- [ ] Different investigation contexts remain isolated.

## Security

- [ ] Tool access is restricted.
- [ ] SQL uses parameterized statements.
- [ ] Retrieved data is treated as untrusted.
- [ ] Backend permissions are enforced.
- [ ] Approval is explicit.
- [ ] Unauthorized writes are rejected.
- [ ] Duplicate operations are prevented.
- [ ] Secrets are excluded from source control.

## Evaluation

- [ ] At least 30 evaluation scenarios exist.
- [ ] Scenario execution is repeatable in mock mode.
- [ ] Metrics are calculated from actual results.
- [ ] Failed scenarios are inspectable.
- [ ] Evaluation reports are generated.
- [ ] Real-model results are distinguishable from mock results.

## Deployment

- [ ] Application runs locally.
- [ ] Database initializes correctly.
- [ ] Synthetic records can be seeded.
- [ ] Automated tests run without a Gemini API key.
- [ ] Startup and recovery procedures are documented.
- [ ] No unnecessary external infrastructure is required.

---

# 26. Final Architecture Principle

TrustTrace must be built as a controlled, evidence-grounded agent application rather than an unrestricted LLM wrapper.

The LLM interprets requests, develops plans and communicates findings. LangGraph manages execution and state transitions. Validated tools retrieve information. Deterministic application logic enforces business rules. SQLite preserves investigation history and checkpoints. Human approval controls consequential actions. The evaluation harness measures whether the complete workflow behaves correctly.

The architecture should make every important operation traceable to a specific application component.

**The central engineering principle is: the model may propose and explain, but the application must validate, authorize, execute and audit.**

Build the smallest architecture that enforces this principle reliably. Expand only when an explicitly measured product requirement justifies additional complexity.