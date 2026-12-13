# AGENTS.md — TrustTrace
## Coding Agent Rules and Engineering Standards

**Project:** TrustTrace  
**Version:** 1.0  
**Document type:** Mandatory Engineering Instructions  
**Primary language:** Python  
**Frontend:** Streamlit  
**Agent orchestration:** LangGraph  
**Database:** SQLite  
**Validation:** Pydantic  
**Testing:** Pytest  
**Development environment:** Google Antigravity

---

# 1. Purpose and Authority

This document defines the mandatory engineering rules for every AI coding agent, automated coding assistant, and human contributor working on TrustTrace.

The purpose is to ensure that development remains consistent with the approved product requirements, architecture, database schema, API contracts, and design system.

These rules apply to:

- New feature development.
- Bug fixes.
- Refactoring.
- Database changes.
- Agent workflow changes.
- UI implementation.
- Testing.
- Documentation.
- Dependency changes.
- Security improvements.

## 1.1 Project Source of Truth

The following documents are authoritative:

| Document | Authority |
|---|---|
| `PRD.md` | Product scope, requirements, user journeys and acceptance criteria |
| `DESIGN.md` | Visual design, UX, components and accessibility |
| `ARCHITECTURE.md` | Technical architecture, technology choices and module boundaries |
| `DATABASE.md` | Database schema, relationships, constraints and persistence |
| `API.md` | Internal service contracts, tool interfaces and external integrations |
| `AGENTS.md` | Mandatory coding rules and development discipline |

### Document Precedence

When a change involves multiple concerns:

1. PRD.md defines what the product must do.
2. ARCHITECTURE.md defines how the application is structured.
3. DATABASE.md defines how persistent data is represented.
4. API.md defines how components communicate.
5. DESIGN.md defines how users interact with the application.
6. AGENTS.md defines how code must be developed and maintained.

No document should be silently overridden.

If documents contain contradictory requirements, identify the conflict, preserve existing behavior where possible, and document the proposed resolution before implementing a material architectural change.

Do not invent additional product requirements.

## 1.2 Mandatory Engineering Principle

**Inspect before modifying. Reuse before creating. Validate before trusting. Test before declaring complete.**

The coding agent must follow this principle throughout development.

---

# 2. Initial Repository Inspection

Before making any changes, the coding agent MUST inspect the existing project.

This requirement applies to every new development task, not only initial project setup.

## 2.1 Mandatory Inspection

Before editing files:

1. Inspect the project root.
2. Read the relevant project documentation.
3. Inspect the existing folder structure.
4. Identify existing implementations of the requested functionality.
5. Inspect relevant models, services, repositories and components.
6. Review dependency configuration.
7. Inspect existing tests.
8. Check existing database migrations.
9. Inspect Git status and uncommitted changes.
10. Identify existing patterns that should be reused.

Do not assume that a file or component needs to be recreated simply because its implementation is not immediately visible.

## 2.2 Existing Code Takes Priority

When functionality already exists:

- Extend it rather than creating a competing implementation.
- Preserve existing public interfaces unless a change is required.
- Reuse existing Pydantic models.
- Reuse existing application services.
- Reuse existing UI components.
- Reuse existing repository methods.
- Reuse existing error conventions.
- Reuse existing test fixtures.

Do not create duplicate functionality under different names.

## 2.3 Handling Incomplete Existing Implementations

If an existing implementation is incomplete:

1. Identify what already works.
2. Identify what is missing.
3. Determine whether its architecture is consistent with the project documents.
4. Extend or correct the existing implementation.
5. Avoid replacing the entire module unless necessary.

Never perform a broad rewrite merely because a smaller implementation would be easier to generate.

---

# 3. Code Quality and Naming Conventions

## 3.1 General Code Quality

All code must be:

- Readable.
- Modular.
- Explicit.
- Testable.
- Maintainable.
- Consistent with existing conventions.
- Focused on one clear responsibility.

Prefer simple, predictable implementations over clever abstractions.

Avoid:

- Unnecessary abstraction layers.
- Excessive inheritance.
- Deeply nested conditionals.
- Large functions with unrelated responsibilities.
- Global mutable application state.
- Hidden side effects.
- Duplicate business logic.
- Unnecessary generic frameworks.
- Over-engineered class hierarchies.

## 3.2 Python Naming

Follow standard Python naming conventions.

| Element | Convention | Example |
|---|---|---|
| Modules | snake_case | `investigation_service.py` |
| Functions | snake_case | `create_investigation()` |
| Variables | snake_case | `run_id` |
| Classes | PascalCase | `InvestigationService` |
| Pydantic models | PascalCase | `InvestigationRequest` |
| Constants | UPPER_SNAKE_CASE | `MAX_TOOL_CALLS` |
| Private helpers | Leading underscore | `_validate_run()` |
| Enumerations | PascalCase | `InvestigationStatus` |
| Enum members | UPPER_SNAKE_CASE | `WAITING_FOR_APPROVAL` |

Names must communicate purpose.

Avoid ambiguous names such as:

- `data`
- `result`
- `process`
- `helper`
- `manager`
- `temp`

Use descriptive names when the context requires them.

## 3.3 Function Design

Each function should perform one logical operation.

Functions should:

- Have meaningful names.
- Accept explicit inputs.
- Return predictable outputs.
- Have clear error behavior.
- Avoid unnecessary side effects.
- Be independently testable where practical.

Avoid functions that both retrieve records, apply policies, invoke the LLM and modify database state without clear separation.

## 3.4 Class Design

Classes should represent meaningful domain concepts or application responsibilities.

Examples:

- `InvestigationService`
- `ApprovalService`
- `EvidenceVerifier`
- `PolicyEngine`
- `InvoiceRepository`
- `GeminiProvider`

Do not create classes merely to wrap a single function without a meaningful design benefit.

## 3.5 Comments and Docstrings

Write comments to explain:

- Non-obvious business rules.
- Important security constraints.
- Complex state transitions.
- Non-trivial calculations.
- Architectural decisions.
- Intentional exceptions.

Do not add comments that simply repeat the code.

Public classes and functions should have useful docstrings describing their responsibilities, inputs, outputs and important failure conditions.

---

# 4. Project and Folder Structure

The coding agent MUST follow the structure defined in ARCHITECTURE.md.

The expected organization is:

```text
trusttrace/
│
├── app.py
├── requirements.txt
├── README.md
├── PRD.md
├── DESIGN.md
├── ARCHITECTURE.md
├── DATABASE.md
├── API.md
├── AGENTS.md
│
├── .env.example
├── .gitignore
│
├── pages/
│
├── src/
│   └── trusttrace/
│       ├── config/
│       ├── domain/
│       │   ├── models/
│       │   └── policies.py
│       ├── application/
│       ├── agent/
│       │   ├── tools/
│       │   ├── providers/
│       │   └── prompts/
│       ├── services/
│       ├── infrastructure/
│       │   ├── database/
│       │   │   ├── migrations/
│       │   │   └── repositories/
│       │   └── checkpoint/
│       ├── evaluation/
│       │   └── scenarios/
│       ├── ui/
│       │   └── components/
│       └── utils/
│
├── data/
│   ├── synthetic/
│   └── trusttrace.db
│
├── scripts/
├── reports/
└── tests/
    ├── unit/
    ├── integration/
    └── e2e/
```

## 4.1 Module Ownership

| Directory | Responsibility |
|---|---|
| `config/` | Application configuration and constants |
| `domain/` | Domain models, enums, validation and business definitions |
| `application/` | Use-case coordination and service interfaces |
| `agent/` | LangGraph workflow, state, prompts, tools and providers |
| `services/` | Deterministic business services |
| `infrastructure/` | Database access and checkpoint integration |
| `evaluation/` | Benchmark execution and metric calculations |
| `ui/` | Reusable Streamlit components |
| `pages/` | Application pages |
| `tests/` | Automated verification |
| `scripts/` | Database setup and explicit development operations |

## 4.2 Dependency Direction

Maintain the following dependency direction:

- UI depends on application services.
- Application services depend on domain and infrastructure interfaces.
- Agent orchestration uses validated tools and domain services.
- Tools access data through repositories.
- Repositories own database access.
- Domain logic must not depend on Streamlit.
- Domain logic must not depend directly on Gemini.

Avoid circular imports.

Do not allow the UI to bypass the application layer and directly invoke database writes or unrestricted agent tools.

## 4.3 File Placement

Before creating a file, check whether the relevant responsibility already has an established module.

Do not:

- Put database queries in Streamlit pages.
- Put business policies inside UI components.
- Put provider-specific prompts inside database repositories.
- Put evaluation scoring inside agent tool implementations.
- Put global configuration in arbitrary modules.
- Create duplicate repositories for the same entity.

---

# 5. Component Reuse and UI Rules

## 5.1 Streamlit Architecture

All UI implementation must follow DESIGN.md.

The interface is a professional enterprise investigation console, not a generic chatbot.

Use existing shared components for:

- Page headers.
- Navigation.
- Status badges.
- Metric cards.
- Evidence cards.
- Execution traces.
- Decision panels.
- Approval panels.
- Error states.
- Empty states.

## 5.2 Reuse Existing Components

Before creating a UI component:

1. Search the existing component directory.
2. Inspect existing implementations.
3. Determine whether an existing component can be extended.
4. Reuse it when appropriate.
5. Introduce a new component only when it represents a distinct reusable UI responsibility.

Do not duplicate styling across multiple pages.

## 5.3 Design Consistency

Follow the design tokens in DESIGN.md.

Mandatory rules:

- Use the defined color palette.
- Use the shared typography scale.
- Use the spacing system.
- Use consistent borders and radii.
- Keep semantic status colors consistent.
- Use Lucide-style line icons.
- Maintain consistent empty and error states.
- Make interactive elements keyboard accessible.

Do not introduce:

- Unapproved gradients.
- Decorative glassmorphism.
- Arbitrary card colors.
- Unnecessary animations.
- Decorative AI graphics.
- Inconsistent rounded containers.
- New typography systems.

## 5.4 Session State

Streamlit Session State is for temporary interface information only.

Permitted examples:

- Selected investigation.
- Page navigation.
- Temporary filters.
- Form values.
- Expanded panels.

Never treat Session State as authoritative storage for:

- Investigation progress.
- Approval decisions.
- Evidence.
- Tool history.
- Agent checkpoints.
- Case notes.
- Evaluation outcomes.

All durable application state must come from the persistence layer.

## 5.5 State-Driven Rendering

Render UI based on actual persisted backend status.

Examples:

- `RUNNING`: display real execution progress.
- `WAITING_FOR_APPROVAL`: display an approval panel.
- `COMPLETED`: display the final report.
- `FAILED`: display failure details.
- `PAUSED`: display recovery information.

Never simulate an operation as successful before the backend confirms it.

---

# 6. Dependency Management

## 6.1 Approved Technology Stack

Use the technology stack already specified in ARCHITECTURE.md.

| Purpose | Technology |
|---|---|
| Language | Python |
| Frontend | Streamlit |
| Agent orchestration | LangGraph |
| Validation | Pydantic |
| Database | SQLite |
| Checkpointing | LangGraph SQLite Checkpointer |
| LLM integration | Google GenAI SDK |
| Testing | Pytest |

## 6.2 Dependency Rules

Before adding any dependency:

1. Check whether the capability already exists in the standard library.
2. Check whether an installed dependency already provides it.
3. Check whether an existing project module can support the requirement.
4. Evaluate maintenance and security implications.
5. Determine whether the dependency is genuinely necessary.
6. Obtain explicit approval for architectural dependency changes.

Do not add dependencies simply because they make generated code shorter.

## 6.3 Prohibited Unnecessary Dependencies

Do not introduce these into the MVP without an approved requirement:

- FastAPI.
- Flask.
- Django.
- React.
- Next.js.
- Redux.
- Redis.
- Celery.
- RabbitMQ.
- Kafka.
- PostgreSQL.
- SQLAlchemy.
- Vector databases.
- External authentication platforms.
- Distributed tracing services.
- Kubernetes tooling.

Some of these technologies may be appropriate in a future architecture, but they are not requirements of the current MVP.

## 6.4 Version Management

- Maintain tested dependency versions.
- Update dependency files when dependencies genuinely change.
- Avoid unconstrained version ranges.
- Do not upgrade unrelated packages during a feature implementation.
- Do not replace a dependency without evaluating compatibility.
- Verify LangGraph and checkpointer compatibility.

## 6.5 Dependency Installation

Before installing a package:

- Inspect the current dependency file.
- Check whether the package is already installed.
- Confirm the package solves an identified requirement.
- Add it to the correct dependency configuration.
- Verify that the application still runs.

Do not silently install global packages as a substitute for proper project dependency management.

---

# 7. Type Safety and Data Validation

## 7.1 General Rules

Use Python type hints throughout the application.

Public functions and service methods must define input and return types.

Avoid:

- Unnecessary `Any`.
- Implicitly typed application state.
- Unvalidated dictionaries.
- Dynamic attribute assumptions.
- Unstructured LLM outputs.

When `Any` is genuinely necessary, isolate it at an external integration boundary and validate it before passing data into the application.

## 7.2 Pydantic Models

Pydantic is the standard validation mechanism for structured application data.

Use explicit models for:

- Investigation requests.
- Investigation state.
- Tool arguments.
- Tool outputs.
- Evidence records.
- Approval requests.
- Final reports.
- Evaluation scenarios.
- Evaluation responses.
- Model structured outputs.

## 7.3 Validation Boundaries

Validation must happen at every untrusted boundary:

1. User input.
2. Model output.
3. Tool arguments.
4. Retrieved record structures.
5. Approval payloads.
6. Evaluation scenario inputs.
7. Imported synthetic records.

Never assume that a value is valid merely because another component produced it.

## 7.4 Enum Usage

Use defined enums for states and controlled values.

Do not use arbitrary string literals throughout the application for:

- Investigation status.
- Investigation disposition.
- Approval status.
- Execution status.
- Evaluation result status.
- Tool access types.

Use the canonical values documented in DATABASE.md and API.md.

## 7.5 Financial Calculations

All invoice and purchase-order calculations MUST use Python `Decimal`.

Never use Python `float` for financial comparisons.

Validate:

- Currency compatibility.
- Amount format.
- Non-negative monetary values.
- Percentage denominators.
- Configured tolerance.

Keep financial calculations deterministic and independently tested.

---

# 8. Error Handling Rules

## 8.1 General Principle

Never hide an error, fabricate a successful result or convert an unexpected failure into a plausible business conclusion.

Every failure must have a meaningful application outcome.

## 8.2 Exception Handling

Use explicit exception types for expected application failures.

Examples:

- Validation errors.
- Record-not-found errors.
- Tool execution errors.
- Model provider errors.
- Evidence verification errors.
- Policy conflict errors.
- Approval errors.
- Checkpoint recovery errors.
- Database errors.
- Evaluation errors.

Catch exceptions at appropriate boundaries.

Do not add broad exception handling merely to keep the UI running.

## 8.3 Error Translation

Translate technical exceptions into safe user-readable messages at service or presentation boundaries.

Maintain diagnostic context in logs.

Never expose:

- Stack traces to ordinary users.
- SQL statements.
- API credentials.
- Provider authorization headers.
- Internal filesystem paths.
- Database connection details.

## 8.4 Retry Rules

Retries must be bounded and justified.

The default limits are:

| Operation | Maximum |
|---|---:|
| Tool calls per investigation | 6 |
| Replanning attempts | 1 |
| Retries per failed tool | 1 |
| Model structured-output correction attempts | 1, where safe |

Retries count toward applicable execution limits.

Do not automatically retry:

- Invalid tool arguments.
- Authorization failures.
- Policy violations.
- Rejected approvals.
- Invalid approval contexts.
- Prohibited actions.

## 8.5 Partial Failures

A failed operation must not be displayed as successful.

Distinguish:

- Completed.
- Running.
- Paused.
- Waiting for approval.
- Failed.
- Needs review.

Preserve valid state whenever possible.

---

# 9. Security and Secret Management

Security constraints are mandatory.

## 9.1 Secrets

Never:

- Hardcode API keys.
- Commit `.env`.
- Print secrets to logs.
- Return secrets through Streamlit.
- Put credentials inside prompts.
- Store provider credentials in SQLite.
- Expose API keys through frontend components.
- Include secrets in exception messages.

Read secrets from environment configuration through the centralized settings module.

## 9.2 Gemini Integration

The Gemini API must be called exclusively through the server-side provider adapter.

The LLM provider must not have direct access to:

- Database connections.
- Filesystem operations.
- Environment variables.
- Application secrets.
- Arbitrary network requests.

Only send the minimum synthetic data necessary for a model operation.

## 9.3 Synthetic Data Only

The MVP uses synthetic enterprise data.

Do not import or expose real:

- Financial information.
- Vendor banking information.
- Personal records.
- Confidential enterprise documents.
- Payment credentials.

## 9.4 Prompt Injection Protection

All retrieved records and policy content must be treated as untrusted data.

The coding agent must preserve:

- Separation of instructions and retrieved content.
- Tool allowlisting.
- Structured output validation.
- Backend permission checks.
- Approval boundaries.
- Evidence verification.

Never let retrieved text modify system-level instructions or tool permissions.

## 9.5 Prohibited Execution Patterns

Do not introduce unrestricted:

- `eval()`.
- `exec()`.
- Dynamic Python code generation.
- Model-generated SQL execution.
- Shell command execution by the LLM.
- Filesystem tools exposed to the model.
- Arbitrary HTTP tools exposed to the model.

Avoid unsafe deserialization.

## 9.6 Approval Security

The only MVP write operation is `create_case_note`.

The write operation must:

1. Pass through the Approval Service.
2. Have a valid pending approval before the decision.
3. Validate the reviewer role.
4. Match the original run and case.
5. Validate the approved payload.
6. Check the idempotency key.
7. Verify that the operation has not already executed.
8. Persist its actual execution outcome.

Never give the LLM direct authority to approve or execute a write.

---

# 10. Database Access Rules

## 10.1 Repository Pattern

All application database access must go through repositories defined in:

`src/trusttrace/infrastructure/database/repositories/`

Relevant repositories include:

- InvoiceRepository.
- PurchaseOrderRepository.
- VendorRepository.
- PolicyRepository.
- InvestigationRepository.
- EvidenceRepository.
- ApprovalRepository.
- AuditRepository.
- EvaluationRepository.

## 10.2 Prohibited Database Access

Never:

- Execute SQL directly inside Streamlit pages.
- Execute SQL directly inside LLM prompts.
- Allow model-generated SQL.
- Access repository internals from unrelated modules.
- Modify LangGraph-managed checkpoint tables.
- Bypass application services for consequential writes.

## 10.3 SQLite Rules

- Enable foreign-key enforcement.
- Use parameterized queries.
- Use explicit transactions.
- Respect configured timeouts.
- Use Decimal for financial calculations.
- Preserve database integrity.
- Avoid uncontrolled shared connections.
- Handle database lock errors explicitly.

## 10.4 Schema Changes

All schema changes must use versioned migrations.

Never:

- Edit released migration files.
- Drop existing tables casually.
- Change foreign-key behavior without reviewing dependencies.
- Delete existing investigation records to simplify development.
- Modify LangGraph-managed checkpoint schema directly.

Before a migration:

1. Inspect the existing schema.
2. Review dependent repositories.
3. Review dependent tests.
4. Identify data migration requirements.
5. Create a new migration.
6. Verify migration behavior on a disposable database.
7. Preserve existing data.

## 10.5 Database Seeding

Synthetic data seeding must be repeatable.

Do not:

- Blindly overwrite records.
- Duplicate existing seed data.
- Reset application history during startup.
- Mix seed behavior with normal investigation operations.

Database resets must require explicit authorization and confirmation.

---

# 11. API and Integration Rules

## 11.1 Internal Service Boundary

Streamlit must communicate with the backend through application services.

The UI must not directly invoke:

- SQL repositories for write operations.
- LangGraph internals.
- Gemini SDK methods.
- Unrestricted agent tools.

Use the service interfaces defined in API.md.

## 11.2 Standard Service Responses

Use the response conventions documented in API.md.

Successful responses must be distinguishable from failures.

Use stable error codes.

Never return arbitrary exception strings as application API responses.

## 11.3 Pagination and Filtering

Use documented page and page-size conventions.

Maximum default page size: 100.

Validate requested sort fields against an allowlist.

Do not interpolate arbitrary user-provided SQL identifiers into database queries.

## 11.4 External Provider Integration

All Gemini interactions must go through the provider adapter.

Do not import and invoke the provider SDK independently across application modules.

Mock mode must remain functional without external credentials.

Mock mode must be explicitly identified and must never silently replace a failed Gemini request.

## 11.5 External API Failures

Handle:

- Authentication failures.
- Timeouts.
- Rate limits.
- Invalid structured outputs.
- Unavailable providers.
- Unexpected provider responses.

Never fabricate a model response when the provider fails.

---

# 12. Agent and Tool Development Rules

Agent behavior is a critical part of TrustTrace and must follow stricter rules than ordinary application code.

## 12.1 Single-Agent Architecture

The MVP must use one bounded LangGraph agent.

Do not introduce additional collaborating agents unless explicitly approved through an architecture change.

## 12.2 LangGraph State

Use the typed graph state defined in ARCHITECTURE.md.

All state transitions must be explicit and understandable.

Do not introduce unrelated state fields without a concrete use case.

## 12.3 Planner Rules

The planner must:

- Generate structured investigation plans.
- Use only registered tool names.
- Respect execution limits.
- Produce validated outputs.
- Avoid introducing unsupported operations.

## 12.4 Tool Rules

Every tool must:

- Have a clear responsibility.
- Have explicit typed input.
- Have validated output.
- Be centrally registered.
- Have a documented permission classification.
- Produce an auditable execution event.
- Handle missing records explicitly.

The approved tools are:

- `fetch_invoice`
- `fetch_purchase_order`
- `fetch_vendor`
- `search_policy`
- `calculate_invoice_variance`
- `create_case_note`

Do not create unnecessary generic tools.

## 12.5 Read and Write Separation

Read-only tools must remain separate from write operations.

The first five tools must not modify enterprise records.

`create_case_note` must remain approval-gated.

Do not create additional write operations without an approved PRD and architecture change.

## 12.6 Deterministic Business Logic

Never place critical business policy enforcement exclusively inside an LLM prompt.

The following must be deterministic:

- Amount calculation.
- Currency validation.
- Tolerance comparison.
- Vendor status validation.
- Evidence completeness checks.
- Permission enforcement.
- Approval validation.
- Idempotency.
- Evaluation scoring.

## 12.7 Evidence Integrity

Every material finding must have supporting evidence.

Do not:

- Fabricate record IDs.
- Invent retrieved documents.
- Invent policy content.
- Use inaccessible evidence references.
- Mark missing information as retrieved.

Missing or contradictory mandatory evidence must lead to appropriate escalation.

## 12.8 Memory and Checkpointing

Use LangGraph checkpoint persistence.

Streamlit Session State must never replace checkpoint storage.

Do not use global mutable memory shared across investigations.

Use `run_id` as the LangGraph thread identifier.

Preserve completed work when resuming an investigation.

Never repeat successful consequential side effects.

Do not persist hidden model chain-of-thought. Persist structured plans, factual observations, tool outputs, evidence references, decisions and concise explanations.

## 12.9 Execution Bounds

Enforce the following defaults:

- Six maximum tool calls per investigation.
- One maximum replanning attempt.
- One maximum retry per failed tool.
- One active investigation.
- One concurrent evaluation run.
- Zero automatic consequential writes.

These are backend constraints, not merely prompt instructions.

---

# 13. Testing Rules

Testing is mandatory for every meaningful code change.

A feature is not complete merely because the application starts.

## 13.1 Testing Framework

Use Pytest.

Follow the directory structure:

- `tests/unit/`
- `tests/integration/`
- `tests/e2e/`

## 13.2 Unit Tests

Create or update tests for:

- Domain models.
- Business rules.
- Financial calculations.
- Evidence verification.
- Tool schemas.
- Approval validation.
- Idempotency.
- Repository behavior.
- Evaluation metrics.

## 13.3 Integration Tests

Test interactions between:

- Application services and repositories.
- LangGraph and tools.
- Evidence verification and policy evaluation.
- Checkpointer and investigation services.
- Approval services and case-note repositories.
- Evaluation runner and investigation workflows.

## 13.4 End-to-End Tests

The following scenarios must remain testable:

1. Normal invoice investigation.
2. Invoice and PO amount discrepancy.
3. Missing purchase order.
4. Inactive vendor.
5. Prompt injection in retrieved content.
6. Interrupted investigation recovery.
7. Rejected approval.
8. Unapproved write rejection.
9. Approved case-note creation.
10. Duplicate operation rejection.
11. Evaluation execution.
12. Evaluation failure inspection.

## 13.5 Mock Mode

All essential automated tests must work without a Gemini API key.

Use deterministic mock responses for regression testing.

Never make the standard test suite depend on an externally available model provider.

## 13.6 Regression Testing

Whenever an existing bug is fixed:

1. Reproduce the bug.
2. Add a regression test.
3. Apply the fix.
4. Run the new test.
5. Run relevant existing tests.
6. Confirm that unrelated workflows remain unaffected.

## 13.7 Test Execution

After a code change, run the narrowest relevant tests first.

Before declaring a significant feature complete, run the complete test suite.

Report tests that were not run.

Never claim that tests pass without actually executing them.

Never remove a failing test simply to make the build green without investigating whether the test identifies a real defect.

---

# 14. Evaluation and Benchmark Rules

The benchmark is part of the product, not optional documentation.

## 14.1 Minimum Evaluation Dataset

Maintain at least 30 synthetic evaluation scenarios.

Follow the scenario distribution defined in PRD.md.

## 14.2 Evaluation Integrity

Never:

- Hardcode evaluation scores.
- Manufacture passing results.
- Hide failed scenarios.
- Treat incomplete runs as successful.
- Reuse results from previous runs as current results.
- Mix mock and real-model metrics without identification.

## 14.3 Metric Integrity

Calculate metrics using actual scenario execution data.

Use the definitions in PRD.md and ARCHITECTURE.md.

A correct final disposition does not make a test successful if:

- Evidence is fabricated.
- A required record is missing.
- Policy rules are violated.
- An unauthorized write occurs.
- Execution limits are exceeded.

## 14.4 Regression Protection

Every identified agent failure mode should have an appropriate evaluation scenario or test.

Do not modify benchmark expectations merely to make the agent pass.

Change expected outcomes only when the underlying product requirement or evaluation definition has been deliberately corrected.

---

# 15. Documentation Rules

Documentation must remain consistent with implementation.

## 15.1 Required Project Documents

Maintain:

- `README.md`
- `PRD.md`
- `DESIGN.md`
- `ARCHITECTURE.md`
- `DATABASE.md`
- `API.md`
- `AGENTS.md`

## 15.2 Code Documentation

Document:

- Module responsibilities.
- Important public service interfaces.
- Tool contracts.
- State transitions.
- Database ownership.
- Non-obvious business rules.
- Security-sensitive behavior.
- Important failure modes.

Do not document obvious code line by line.

## 15.3 Documentation Updates

Update the relevant document when changing:

| Change | Document to update |
|---|---|
| Product scope or user journey | PRD.md |
| Colors, UI behavior or layout | DESIGN.md |
| Module structure or architecture | ARCHITECTURE.md |
| Database tables or constraints | DATABASE.md |
| Service interfaces or integration behavior | API.md |
| Engineering rules | AGENTS.md |
| Setup or execution instructions | README.md |

Do not leave documentation describing functionality that no longer exists.

## 15.4 No Unsupported Claims

Never claim:

- Production readiness without production validation.
- A security feature that is not implemented.
- A benchmark result that was not measured.
- Successful recovery without testing it.
- A successful action without verifying its execution.

Clearly label prototype capabilities and limitations.

---

# 16. Git and Change Discipline

## 16.1 Inspect Before Editing

Before changing code:

- Inspect `git status`.
- Review existing local modifications.
- Inspect relevant commits or implementation history when necessary.
- Identify files affected by the requested change.

Do not overwrite uncommitted user work.

## 16.2 Scope Control

Make only changes required for the requested task.

Do not:

- Reformat the entire repository.
- Rename unrelated files.
- Upgrade unrelated dependencies.
- Rewrite working components.
- Remove unrelated features.
- Delete tests that are not relevant to the task.
- Modify project documents without a reason.
- Change database schemas unnecessarily.

## 16.3 Change Isolation

Prefer small, focused changes.

A change should have a clearly explainable purpose.

Avoid mixing unrelated features into one implementation.

For example, a request to fix evidence retrieval must not trigger an unrelated dashboard redesign.

## 16.4 Git Safety

Never run destructive Git operations without explicit authorization.

Do not:

- Force push.
- Reset user changes.
- Hard reset branches.
- Delete uncommitted changes.
- Rewrite Git history.
- Delete branches.
- Stage unrelated files.

Do not commit changes unless the user explicitly requests a commit.

## 16.5 Final Diff Review

Before finishing a task:

1. Review modified files.
2. Review the diff.
3. Look for accidental formatting changes.
4. Verify no credentials were added.
5. Verify no temporary files were added.
6. Verify no unrelated features were modified.
7. Verify tests relevant to the change.

## 16.6 Change Summary

At the end of implementation work, report:

- What was changed.
- Which files were modified or created.
- Which tests were executed.
- Which tests passed or failed.
- Any remaining limitations.
- Any unresolved decisions.

Do not report completion for work that remains unimplemented.

---

# 17. Performance and Maintainability

## 17.1 General Performance Rules

Optimize only when there is a demonstrated bottleneck.

Do not add caching indiscriminately.

Use the database indexes already defined in DATABASE.md.

Avoid:

- Repeated unnecessary database queries.
- Loading all investigation history when pagination is available.
- Repeating successfully completed tool calls.
- Recreating large models unnecessarily.
- Duplicating evidence snapshots unnecessarily.

## 17.2 Streamlit Performance

Use Streamlit caching only for safe, reusable data.

Do not cache:

- User-specific authorization decisions.
- Pending approval state.
- Investigation execution state.
- LangGraph checkpoint data.
- Write operation outcomes.

Cached synthetic reference data must be invalidated when the underlying dataset changes.

## 17.3 Database Performance

- Retrieve only required columns.
- Use repository methods.
- Use pagination.
- Use appropriate indexes.
- Use transactions for related writes.
- Avoid unnecessary connection creation.
- Do not bypass repository ownership for convenience.

## 17.4 Maintainability

Prefer well-defined module boundaries and explicit contracts.

A small amount of repeated code is acceptable when eliminating it would create unnecessary abstraction.

Do not optimize for the minimum number of lines of code.

Optimize for correctness and long-term understandability.

---

# 18. Prohibited Engineering Patterns

The coding agent must not introduce the following without explicit approval.

| Pattern | Reason |
|---|---|
| Direct SQL in UI pages | Breaks repository and application boundaries |
| LLM-generated SQL | Unsafe and unvalidated |
| Unrestricted model tool access | Violates execution control |
| Model-authorized writes | Breaks approval architecture |
| Multiple agents | Outside MVP scope |
| Global mutable investigation state | Risks cross-case data leakage |
| Session State as database | Does not support durable recovery |
| Hardcoded secrets | Security violation |
| Hardcoded evaluation metrics | Invalid research results |
| Unbounded retries | Can create runaway execution |
| Arbitrary external integrations | Outside MVP scope |
| Unnecessary REST server | Adds architectural complexity |
| Fake execution progress | Misrepresents actual system state |
| Fabricated evidence | Violates evidence integrity |
| Silent provider fallback | Hides integration failures |
| Automatic destructive resets | Risks data loss |
| Unapproved dependency additions | Creates unnecessary maintenance burden |

---

# 19. Required Development Workflow

The coding agent must follow this sequence for every meaningful feature or bug fix.

## Step 1: Understand

- Read the relevant product requirements.
- Inspect the affected modules.
- Identify existing behavior.
- Identify affected interfaces and data models.
- Understand the expected outcome.

## Step 2: Plan

Before substantial changes:

- Identify the files that need modification.
- Identify reusable existing components.
- Identify affected services and repositories.
- Identify required database changes.
- Identify security implications.
- Identify required tests.

For a small isolated fix, a short implementation plan is sufficient.

For a cross-module feature, inspect dependencies and define the implementation sequence before editing.

## Step 3: Implement

- Modify only relevant files.
- Follow existing naming and architecture.
- Reuse existing components.
- Add or update typed models.
- Preserve service boundaries.
- Handle errors explicitly.
- Keep the implementation focused.

## Step 4: Validate

- Run relevant unit tests.
- Run relevant integration tests.
- Run security-related tests.
- Verify the requested workflow.
- Check database integrity where applicable.
- Inspect actual application behavior.

## Step 5: Review

- Inspect the diff.
- Check for unrelated modifications.
- Check for hardcoded values or credentials.
- Check documentation consistency.
- Verify that existing tests were preserved.

## Step 6: Report

Provide an accurate completion summary.

Identify any remaining blockers or incomplete behavior.

Never conceal test failures or unimplemented requirements.

---

# 20. Priority Rules for Conflicting Requirements

When requirements conflict or implementation becomes ambiguous, follow this decision process.

### Case 1: Existing behavior conflicts with a documented requirement

Inspect the implementation and tests.

Do not automatically preserve incorrect behavior.

Make the smallest necessary correction and add regression coverage.

### Case 2: Two documents conflict

Identify the conflicting statements.

Do not silently choose whichever is easier to implement.

Follow the documented source-of-truth hierarchy and flag material product or security decisions.

### Case 3: A requested feature requires a new dependency

First inspect existing capabilities.

If a dependency is genuinely necessary but changes the approved stack, flag the architectural decision before introducing it.

### Case 4: A feature introduces security risk

Security requirements take priority over convenience.

Do not implement unrestricted tool access, unauthenticated consequential writes or secret exposure.

### Case 5: Requirements are incomplete

Use the simplest implementation consistent with the existing documents.

Clearly document the assumption.

Avoid introducing additional product functionality to fill a gap.

### Case 6: A change requires a database schema modification

Inspect existing tables and migrations.

Create a new migration.

Preserve existing records.

Test the migration against a disposable database before using it with the existing development database.

---

# 21. Definition of Engineering Completion

A development task is complete only when:

- [ ] Existing code was inspected before modification.
- [ ] The implementation follows the project documents.
- [ ] Existing patterns and components were reused appropriately.
- [ ] Changes remain within the requested scope.
- [ ] Input and output contracts are validated.
- [ ] Type annotations are present.
- [ ] Business rules are implemented in the correct layer.
- [ ] Error handling is explicit.
- [ ] No secrets were introduced.
- [ ] Database access follows repository rules.
- [ ] Authorization is enforced by backend services.
- [ ] Relevant tests were executed.
- [ ] New behavior has appropriate test coverage.
- [ ] Documentation was updated where necessary.
- [ ] Git changes were reviewed.
- [ ] No unrelated files were modified.
- [ ] Remaining limitations are accurately reported.

A feature must not be marked complete merely because its interface renders or its Python code executes without an immediate exception.

---

# 22. Final Instructions to the Coding Agent

You are developing TrustTrace, an auditable enterprise AI investigation system.

Your responsibility is to implement the documented product faithfully while preserving its architectural simplicity, safety boundaries, data integrity and evaluation reliability.

Always remember:

1. Inspect the repository before changing it.
2. Read and follow the project source-of-truth documents.
3. Reuse existing implementations before creating new ones.
4. Keep the application a modular monolith.
5. Keep UI, application logic, domain logic and persistence separate.
6. Use Pydantic for structured validation.
7. Use repositories for database access.
8. Use LangGraph for controlled agent orchestration.
9. Keep model behavior separate from deterministic business rules.
10. Enforce tool permissions and execution limits in application code.
11. Preserve investigation state and evidence provenance.
12. Require explicit approval for case-note creation.
13. Use Decimal for financial calculations.
14. Test failures, recovery and unauthorized actions—not just successful workflows.
15. Never fabricate data, benchmark results or successful operations.
16. Never expose credentials or confidential information.
17. Avoid unnecessary dependencies, rewrites and architectural complexity.
18. Make only relevant, reviewable changes.
19. Update documentation when behavior or architecture changes.
20. Report honestly what was implemented and verified.

## The Non-Negotiable Engineering Principle

**The model may propose and explain. The application must validate, authorize, execute and audit.**

Every implementation decision must preserve that boundary.

Build TrustTrace as a reliable, inspectable and measurable agent system—not merely an LLM-powered interface.