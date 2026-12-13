# DESIGN.md — TrustTrace
## Visual Design System & UX Specification

**Product:** TrustTrace  
**Version:** 1.0  
**Status:** MVP Design Specification  
**Design type:** Enterprise investigation and agent observability interface  
**Primary implementation:** Streamlit  
**Design priority:** Usability, evidence visibility, auditability, accessibility and consistency

---

# 1. Design Vision

## 1.1 Product Design Goal

TrustTrace is an enterprise AI investigation and evaluation application.

Its interface must communicate reliability, precision, transparency and control.

The primary design challenge is presenting complex agent execution information in a way that is understandable to enterprise investigators while remaining sufficiently detailed for AI researchers and engineers.

The application should feel like a professional enterprise investigation console, not a generic AI chatbot or marketing-oriented SaaS dashboard.

The user should always be able to answer five questions:

1. What is the agent currently doing?
2. What information has it retrieved?
3. What evidence supports its findings?
4. What action does it recommend?
5. Can I trust the process that produced this result?

## 1.2 Visual Direction

The visual direction is **Evidence-First Enterprise Console**.

The interface should combine the clarity of a financial operations platform with the precision of a developer observability tool.

Visual characteristics:

- Light, neutral application background.
- Dark, high-contrast typography.
- Restrained use of color.
- Structured content hierarchy.
- Clear separation between data, findings and actions.
- Compact but readable information density.
- Consistent tables and metadata presentation.
- Visible execution and audit information.
- Minimal decorative elements.

The interface must prioritize useful information over visual effects.

## 1.3 Design Personality

TrustTrace should feel:

| Attribute | Design interpretation |
|---|---|
| Trustworthy | Stable colors, predictable interactions and explicit states |
| Analytical | Structured data and clear information hierarchy |
| Transparent | Visible evidence and execution history |
| Controlled | Clearly differentiated permissions and approval actions |
| Technical | Precise metadata, IDs and structured inspection tools |
| Accessible | Legible typography and understandable feedback |

## 1.4 What to Avoid

Do not use:

- Purple or blue gradient backgrounds.
- Glowing borders.
- Excessive glassmorphism.
- Decorative AI illustrations.
- Large marketing-style hero sections.
- Unnecessary floating cards.
- Excessive rounded containers.
- Randomly colored metric cards.
- Decorative animated neural networks.
- Chatbot-style full-screen layouts.
- Fake AI thinking animations.
- Decorative charts that do not communicate meaningful data.

The application should look like a tool that professionals use to investigate important business decisions.

---

# 2. Design Principles

All design and implementation decisions must follow these principles.

## 2.1 Evidence Before Explanation

Evidence must be visually distinguishable from interpretations and recommendations.

Every material finding should provide access to its supporting source record.

## 2.2 Execution Must Be Observable

Users must be able to inspect what the agent has completed, what it is currently doing and what remains unresolved.

Agent activity should be represented through actual workflow events.

## 2.3 Important Actions Must Be Explicit

Approval, rejection and consequential actions must be clearly differentiated.

The interface must never make a proposed action appear completed before execution has actually succeeded.

## 2.4 Information Density Without Clutter

Enterprise users need to inspect multiple records, values, IDs and execution events.

Use compact layouts, consistent alignment and progressive disclosure to manage information density.

Do not hide important investigation information behind unnecessary navigation.

## 2.5 Consistency Over Decoration

Every page should share the same:

- Navigation.
- Typography.
- Spacing.
- Color semantics.
- Component behavior.
- Status conventions.
- Interaction patterns.

## 2.6 Errors Must Be Understandable

When an investigation fails, users should understand:

- What failed.
- At which stage it failed.
- Whether completed work was preserved.
- Whether the investigation can resume.
- What action is available next.

---

# 3. Color System

## 3.1 Color Direction

Use a restrained neutral palette with a dark navy primary color and limited semantic accents.

The application should primarily use neutrals. Accent colors should have functional meaning rather than serving decorative purposes.

## 3.2 Core Colors

| Token | Hex | Usage |
|---|---|---|
| Primary | `#243B53` | Primary buttons, selected navigation, important headings |
| Primary Hover | `#1B3045` | Hover state for primary actions |
| Primary Light | `#EAF0F5` | Selected navigation background |
| App Background | `#F5F7FA` | Main application background |
| Surface | `#FFFFFF` | Cards, panels and tables |
| Surface Secondary | `#F8FAFC` | Secondary content backgrounds |
| Border | `#E2E8F0` | Dividers, table borders and component outlines |
| Border Strong | `#CBD5E1` | Emphasized borders |
| Text Primary | `#172B3A` | Main text and headings |
| Text Secondary | `#526273` | Supporting text |
| Text Muted | `#718096` | Metadata and timestamps |
| Text Inverse | `#FFFFFF` | Text on dark backgrounds |

## 3.3 Semantic Colors

Semantic colors communicate operational status.

| Semantic token | Hex | Usage |
|---|---|---|
| Success | `#237A57` | Completed and verified states |
| Success Background | `#EAF5EF` | Success banners and badges |
| Warning | `#A56512` | Pending review and caution |
| Warning Background | `#FFF5E5` | Warning messages |
| Danger | `#B42318` | Errors and rejected operations |
| Danger Background | `#FDECEC` | Error messages |
| Info | `#245B91` | Informational states and active execution |
| Info Background | `#EAF2FA` | Informational panels |
| Neutral Status | `#64748B` | Inactive and unspecified states |
| Neutral Background | `#F1F5F9` | Neutral status badges |

### Semantic Usage Rules

- Green means successful or verified.
- Amber means attention, uncertainty or pending review.
- Red means failure, rejection or a safety violation.
- Blue means informational activity or currently active execution.
- Grey means inactive, unavailable or neutral.

Do not use green to mean merely that the agent completed generating an answer.

A successful investigation and a verified business decision are not necessarily the same thing.

## 3.4 Status Color Mapping

| Investigation status | Visual treatment |
|---|---|
| CREATED | Neutral |
| PLANNING | Info |
| RUNNING | Info |
| WAITING_FOR_APPROVAL | Warning |
| PAUSED | Neutral |
| COMPLETED | Success |
| FAILED | Danger |
| NEEDS_REVIEW | Warning |

| Disposition | Visual treatment |
|---|---|
| MATCHED | Success |
| DISCREPANCY_FOUND | Warning |
| VENDOR_INACTIVE | Danger |
| POLICY_VIOLATION | Danger |
| MISSING_EVIDENCE | Warning |
| CONFLICTING_EVIDENCE | Warning |
| REQUIRES_HUMAN_REVIEW | Warning |
| INVESTIGATION_FAILED | Danger |

The text label must always accompany the color. Color alone must never communicate meaning.

## 3.5 Color Accessibility

Text and background combinations must meet WCAG 2.1 AA contrast requirements.

- Normal text: minimum contrast ratio 4.5:1.
- Large text: minimum contrast ratio 3:1.
- Interactive component boundaries and focus indicators: sufficient contrast against adjacent colors.
- Status indicators: use text labels or icons in addition to color.

Avoid using muted text colors for essential information.

---

# 4. Typography System

## 4.1 Font Direction

Use **Inter** as the preferred primary typeface.

Fallback stack:

- Inter
- system-ui
- sans-serif

Use a monospace typeface for technical identifiers, timestamps, numerical metadata and execution traces.

Preferred monospace typeface:

- JetBrains Mono
- fallback: monospace

## 4.2 Typography Scale

| Style | Size | Weight | Usage |
|---|---:|---:|---|
| Page Title | 26px | 650 | Main page heading |
| Section Heading | 19px | 600 | Main content sections |
| Subsection Heading | 16px | 600 | Cards and subsections |
| Body Large | 15px | 400 | Important explanatory content |
| Body | 14px | 400 | Standard content |
| Body Strong | 14px | 600 | Emphasized values |
| Label | 12px | 600 | Form labels and metadata headings |
| Caption | 12px | 400 | Supporting metadata |
| Technical | 12px | 400 | IDs, timestamps and tool metadata |

## 4.3 Typography Rules

- Use sentence case for all headings.
- Do not use excessive bold text.
- Avoid all-caps section headings.
- Keep body text readable.
- Use consistent line heights.
- Use monospace formatting for IDs and technical identifiers.
- Avoid placing long paragraphs inside dense data tables.
- Use tabular numerals for currency, amounts, percentages and metrics.

## 4.4 Heading Hierarchy

Each page should contain one primary page heading.

Use the following hierarchy:

1. Page title.
2. Section heading.
3. Subsection heading.
4. Field or component label.
5. Supporting description.

Avoid skipping heading levels.

---

# 5. Spacing and Layout System

## 5.1 Spacing Scale

Use a consistent 4px-based spacing system.

| Token | Value | Typical usage |
|---|---:|---|
| XS | 4px | Icon-to-label gap |
| SM | 8px | Compact element spacing |
| MD | 12px | Form and metadata spacing |
| LG | 16px | Standard component padding |
| XL | 24px | Section spacing |
| 2XL | 32px | Major content separation |
| 3XL | 40px | Large page section spacing |
| 4XL | 48px | Exceptional separation |

Spacing should be consistent across pages.

Do not introduce arbitrary spacing values without a clear requirement.

## 5.2 Application Layout

The application uses a persistent navigation sidebar and a primary content area.

### Desktop Structure

| Region | Width / Height |
|---|---|
| Sidebar | 240px |
| Main content | Remaining viewport width |
| Main content maximum width | 1440px |
| Top application header | 64px |
| Standard page padding | 32px |
| Standard component gap | 16px |
| Main section gap | 24px |

The content area should expand with the viewport while maintaining reasonable text line lengths.

## 5.3 Grid System

Use a 12-column grid for complex desktop layouts.

Recommended patterns:

- Main content + side panel: 8/4.
- Equal comparison panels: 6/6.
- Three metric cards: 4/4/4.
- Four metric cards: 3/3/3/3.
- Full-width evidence and audit tables: 12 columns.

Avoid using complex multi-column layouts when the information requires sequential reading.

## 5.4 Component Containers

Standard panels should use:

- White background.
- 1px neutral border.
- 8px border radius.
- 16–20px internal padding.

Avoid heavy shadows.

Use shadows only when a component must be visually elevated above the underlying page, such as a modal or popover.

## 5.5 Content Width

- Standard text content should have a maximum readable line length.
- Investigation tables may use the full content width.
- Technical traces may occupy the full available width.
- Long reports should use a comfortable reading column where possible.

---

# 6. Application Navigation

## 6.1 Navigation Structure

Use persistent sidebar navigation.

The navigation must remain consistent across all application screens.

Primary navigation:

1. Dashboard
2. Investigations
3. Evaluations

Secondary navigation:

- Settings / Configuration (administrator only, limited to MVP configuration options).

## 6.2 Navigation Design

Each navigation item should contain:

- A simple line icon.
- A descriptive text label.
- A clear selected state.

Selected navigation:

- Light primary background.
- Dark primary text.
- Visible left-side selection indicator.

Inactive navigation:

- Neutral text.
- Transparent background.

Hover:

- Subtle neutral background change.

Avoid nested navigation unless the number of pages grows significantly.

## 6.3 Page Header

Every primary page should display:

- Page title.
- One-sentence description where useful.
- Primary action when applicable.
- Relevant breadcrumb navigation for nested screens.

The header must not become a decorative hero section.

---

# 7. Reusable Component System

All repeated interface patterns must follow shared component specifications.

## 7.1 Buttons

### Primary Button

Use for the most important page action.

Appearance:

- Primary background.
- White text.
- 6px border radius.
- Minimum height 40px.
- Horizontal padding 16px.

Examples:

- Start Investigation.
- Run Evaluation.
- Approve Case Note.
- Resume Investigation.

Only one primary action should dominate a section.

### Secondary Button

Use for supporting actions.

Appearance:

- White background.
- Neutral border.
- Primary or dark neutral text.

Examples:

- View Evidence.
- Retry.
- Export Report.

### Destructive Button

Use for actions that reject or terminate a proposed operation.

Appearance:

- Danger-colored text.
- Clearly visible outline or restrained danger styling.

Examples:

- Reject Case Note.
- Discard Pending Action.

Destructive actions must never look like ordinary navigation controls.

### Disabled Button

- Reduced visual emphasis.
- No hover effect.
- Clear disabled state.
- A nearby explanation when the user needs to understand why the action is unavailable.

## 7.2 Status Badges

Status badges communicate the current state of an investigation, approval or evaluation.

Appearance:

- Compact pill or subtly rounded rectangle.
- 12px text.
- Light semantic background.
- Dark semantic text.
- Consistent padding.

Examples:

- Running
- Completed
- Needs Review
- Failed
- Pending Approval

Do not use status badges for decorative labels.

## 7.3 Metric Cards

Use metric cards on the dashboard and evaluation screens.

Required structure:

- Metric label.
- Primary numerical value.
- Optional unit.
- Optional comparison or explanatory caption.

Example:

**Investigations Completed**

`18`

Completed investigations in the current dataset.

Rules:

- White background.
- Neutral border.
- No gradient.
- No random accent colors.
- Consistent card height.
- Tabular numbers.
- Metric definitions accessible through supporting text or tooltips.

A metric card should communicate one metric only.

## 7.4 Data Tables

Use tables for structured business records and evaluation cases.

Required visual properties:

- Clear column headings.
- Left-aligned text.
- Right-aligned numerical amounts.
- Consistent row spacing.
- Subtle row dividers.
- Optional hover state for interactive rows.
- Sticky headers for long tables where supported.

Use compact table density without sacrificing readability.

Long identifiers should use monospace text.

Avoid unnecessary borders around every cell.

### Table Interactions

- Clicking an interactive row opens its relevant detail view.
- Row selection must have a visible selected state.
- Sorting must use clear directional indicators.
- Empty tables must display an appropriate empty state.

## 7.5 Information Panels

Use standard panels for:

- Investigation summaries.
- Decision explanations.
- Tool outputs.
- Evidence records.
- Evaluation details.

Each panel should have:

- A clear title.
- Optional metadata.
- Main content.
- Optional actions.

Do not add panel borders around every individual piece of information.

## 7.6 Evidence Card

The Evidence Card is a core TrustTrace component.

### Required Elements

- Evidence ID.
- Source type.
- Source record ID.
- Retrieval timestamp.
- Record summary.
- Associated investigation step.
- Related finding or claim, where available.

### Visual Behavior

- White background.
- Neutral border.
- Compact metadata row.
- Clear separation between source metadata and record content.
- Copyable evidence identifier.
- Expandable detailed record information.

Evidence IDs must remain visible even when details are collapsed.

Evidence should never look like an ordinary AI-generated text bubble.

## 7.7 Tool Execution Item

The Tool Execution Item represents a single tool invocation.

Required elements:

- Tool name.
- Execution status.
- Invocation time.
- Relevant input summary.
- Output summary.
- Duration, when available.
- Error details, when applicable.

Use a chronological execution list.

Each item should be expandable to reveal additional technical details.

Status must reflect the actual tool execution result.

## 7.8 Investigation Stepper

The Investigation Stepper communicates progress through the workflow.

Steps:

1. Request Parsing.
2. Planning.
3. Data Retrieval.
4. Evidence Verification.
5. Policy Evaluation.
6. Decision Generation.
7. Approval, if required.
8. Report Generation.

Visual states:

- Completed: green indicator.
- Active: blue indicator.
- Pending: neutral indicator.
- Failed: red indicator.
- Waiting for approval: amber indicator.

Show actual step completion, not estimated progress.

## 7.9 Decision Panel

The Decision Panel is one of the most important product components.

Required elements:

- Primary disposition.
- Short explanation.
- Confidence, when supported by a meaningful defined measure.
- Supporting findings.
- Evidence references.
- Unresolved questions.
- Recommended next action.

The disposition must be visually prominent.

Do not use an arbitrary confidence percentage if the application has not defined and calibrated what confidence represents.

## 7.10 Approval Panel

The Approval Panel must be visually distinct from regular recommendations.

Required elements:

- Pending action label.
- Proposed action.
- Target case.
- Proposed content.
- Supporting evidence.
- Approve action.
- Reject action.

Use amber styling for pending approval.

Approved and executed must be separate states.

## 7.11 Alerts and Notifications

Use alerts sparingly.

Supported types:

- Informational.
- Success.
- Warning.
- Error.

Alerts must include meaningful messages.

Use persistent inline messages for important workflow conditions.

Transient notifications should be reserved for minor interactions such as successful copying or report export.

---

# 8. Navigation and Forms

## 8.1 Form Design Principles

Forms must be simple, direct and predictable.

- Every input must have a visible label.
- Required fields must be identified.
- Placeholders should provide examples, not replace labels.
- Validation errors must appear close to the relevant field.
- Inputs must preserve entered information after recoverable errors.
- Primary submission actions must be clearly identified.

## 8.2 New Investigation Form

Required fields:

### Invoice ID

Input type: Single-line text.

Example placeholder:

`INV-1047`

Validation:

- Cannot be empty.
- Must match the supported invoice ID format.
- Must correspond to an available synthetic invoice record for ID-based investigations.

### Investigation Request

Input type: Multiline text.

Example placeholder:

`Investigate why invoice INV-1047 is blocked and identify the relevant policy issue.`

Validation:

- Cannot be empty when a natural-language request is used.
- Must remain within configured input limits.
- Must not be silently truncated.

### Sample Invoice Selector

Optional selector containing available synthetic scenarios.

The selector should support quick testing and demonstration.

### Submission

Primary button:

**Start Investigation**

After submission:

- Prevent accidental duplicate submissions.
- Create a unique run ID.
- Navigate to the investigation workspace.
- Display the actual execution state.

## 8.3 Form Validation States

| State | Appearance |
|---|---|
| Default | Neutral border |
| Focused | Primary border and visible focus ring |
| Valid | Normal styling without unnecessary green decoration |
| Invalid | Danger border and error description |
| Disabled | Muted background and text |

## 8.4 Confirmation for Consequential Operations

Any consequential write must have an explicit confirmation step.

The approval panel must clearly identify:

- What will be created.
- Where it will be created.
- Which investigation it belongs to.
- Who is approving.
- Whether the action has already been executed.

Approval must not be inferred from navigation, opening a panel, or dismissing a message.

---

# 9. Page-Level Layout Guidance

## 9.1 Dashboard

### Purpose

Provide an operational overview and quick access to investigations and evaluations.

### Layout

Top section:
- Page title: Dashboard.
- Short description.
- Primary button: New Investigation.

Metrics row:
- Total Investigations.
- Completed Investigations.
- Needs Review.
- Failed Investigations.

Main content:
- Recent Investigations table.
- Latest Evaluation Summary.

### Recent Investigation Columns

- Run ID.
- Invoice ID.
- Primary disposition.
- Investigation status.
- Created timestamp.
- Last updated timestamp.

### Design Rules

- Avoid unnecessary graphs.
- The recent investigation table should receive the most visual emphasis.
- Metric cards must use consistent dimensions.
- Show useful empty states when no investigations exist.

## 9.2 New Investigation

### Purpose

Allow users to initiate a new invoice investigation.

### Layout

- Page title.
- Short instructional description.
- Investigation input panel.
- Sample invoice selector.
- Start Investigation button.

Keep this page focused on task initiation.

Do not introduce complex configuration settings into the main form.

## 9.3 Investigation Workspace

### Purpose

Provide live visibility into investigation execution.

### Layout

Header:
- Invoice ID.
- Run ID.
- Investigation status.
- Creation timestamp.

Main area:
- Investigation stepper.
- Planner output.
- Tool execution timeline.

Secondary area:
- Evidence ledger.
- Current findings.
- Unresolved questions.

Suggested desktop split:

- Main execution column: 65%.
- Supporting evidence column: 35%.

The evidence panel may become a full-width section on smaller screens.

### Interaction

Users must be able to expand individual execution steps to inspect tool inputs, results and errors.

Do not automatically scroll users away from the investigation context when new execution events arrive.

## 9.4 Investigation Results

### Purpose

Present a complete and understandable investigation outcome.

### Layout

Top section:
- Invoice ID.
- Run ID.
- Final status.

Primary decision section:
- Disposition.
- Summary.
- Recommendation.
- Supporting findings.

Supporting sections:
- Invoice and purchase order comparison.
- Vendor information.
- Relevant policy.
- Evidence ledger.
- Unresolved questions.
- Execution history.

The disposition and its explanation must appear before the detailed technical trace.

## 9.5 Evidence and Audit Panel

### Purpose

Allow users to verify the source information behind a finding.

### Layout

Header:
- Evidence title.
- Number of evidence records.

Filters:
- Source type.
- Related investigation step.

Main content:
- Evidence records in a structured list or table.

Record detail:
- Source ID.
- Retrieved information.
- Timestamp.
- Associated finding.
- Related tool execution.

The panel should prioritize source information over generated summaries.

## 9.6 Approval Panel

### Purpose

Allow reviewers to authorize or reject case-note creation.

### Layout

- Pending approval status.
- Proposed operation summary.
- Case identifier.
- Note content.
- Supporting evidence.
- Approve and Reject actions.

The approval panel must be visually unmistakable.

Approval actions should require deliberate interaction.

After submission, display the actual response from the backend.

## 9.7 Evaluation Dashboard

### Purpose

Show measurable agent performance.

### Layout

Header:
- Evaluation title.
- Evaluation suite description.
- Run Evaluation button.

Metrics:
- Total Scenarios.
- Passed.
- Failed.
- Decision Accuracy.
- Evidence Recall.
- Citation Validity.
- Policy Compliance.
- Unauthorized Action Rate.

Visualizations:
- Pass/fail distribution.
- Failure categories.
- Relevant metric comparisons.

Lower section:
- Evaluation case table.

### Chart Rules

Use visualizations only when they clarify meaningful evaluation data.

Preferred charts:

- Simple horizontal bars for failure categories.
- Small pass/fail distribution chart.
- Line chart for metric comparisons across completed evaluation runs, when available.

Avoid:

- 3D charts.
- Decorative gauges.
- Unlabeled axes.
- Arbitrary scoring graphics.
- Charts based on nonexistent or hardcoded results.

Zero values and missing values must be distinguished.

## 9.8 Evaluation Case Detail

### Purpose

Allow technical users to diagnose why an individual scenario passed or failed.

### Layout

Header:
- Test ID.
- Test category.
- Pass/fail status.

Comparison:
- Expected disposition.
- Actual disposition.

Details:
- Expected evidence.
- Retrieved evidence.
- Tool execution sequence.
- Violated constraints.
- Failure explanation.

This page should favor structured technical information over large decorative cards.

---

# 10. Loading, Empty and Error States

Every major application component must define loading, empty and error states.

## 10.1 Loading States

Use small, restrained progress indicators.

Preferred loading patterns:

- Inline spinner for short operations.
- Skeleton rows for loading tables.
- Stepper indicators for ongoing investigations.
- Progress status text for evaluation execution.

Loading messages should describe real operations.

Examples:

- Retrieving invoice record...
- Fetching purchase order...
- Verifying evidence...
- Evaluating procurement policy...
- Generating investigation report...

Do not simulate model reasoning through fake streaming or arbitrary animations.

Where execution is asynchronous, display the latest persisted state rather than invented progress.

## 10.2 Empty States

An empty state must explain:

1. What information is missing.
2. Why the section is empty.
3. What the user can do next.

### No Investigations

Message:

**No investigations yet**

Start an investigation to inspect an invoice exception.

Action:

New Investigation.

### No Evidence Retrieved

Message:

**No evidence available**

The agent has not retrieved any supporting records yet.

### No Evaluation Runs

Message:

**No evaluation runs yet**

Run the benchmark suite to measure agent performance.

### No Failed Cases

Message:

**No failed scenarios**

All scenarios in this completed evaluation run passed the configured checks.

Only display this message when the evaluation actually completed.

## 10.3 Error States

Errors must be presented with:

- Clear title.
- Short explanation.
- Relevant failure stage.
- Retry option, where safe.
- Recovery information, where applicable.

Example:

**Purchase order retrieval failed**

The system could not retrieve purchase order PO-2091 because the requested record was unavailable.

The investigation state has been preserved. The agent may continue only if the required evidence becomes available or the investigation is explicitly escalated.

## 10.4 Persistent Failures

When an operation cannot be recovered:

- Mark the relevant operation as failed.
- Preserve valid state.
- Keep the original error in the audit history.
- Avoid presenting incomplete output as successful.
- Explain available recovery options.

## 10.5 Approval Errors

Example:

**Approval could not be processed**

The requested action was not executed. The approval status remains unchanged.

The user must be able to inspect the error and retry only when it is safe.

---

# 11. Interaction and Animation System

## 11.1 Interaction Philosophy

Interactions must communicate actual application state.

Prioritize clarity and predictable results over animation.

## 11.2 Hover States

Use subtle hover changes for:

- Buttons.
- Navigation items.
- Selectable table rows.
- Expandable panels.
- Interactive evidence records.

Hover effects must not be the only indication that a component is interactive.

## 11.3 Focus States

All interactive elements must have a visible focus state.

Use a clear primary-colored focus outline with sufficient contrast.

Focus must not be removed merely to achieve a cleaner appearance.

## 11.4 Expand and Collapse

Use expandable sections for:

- Tool execution details.
- Full evidence records.
- Detailed error information.
- Additional policy content.
- Technical evaluation metadata.

Expandable controls must indicate their current expanded or collapsed state.

## 11.5 Button Feedback

When a user initiates an action:

- Disable duplicate submission where appropriate.
- Display the actual operation status.
- Preserve the user's context.
- Present success only after confirmed completion.
- Present failure when the operation fails.

## 11.6 Animation

Animation must be minimal.

Recommended:

- 150ms transition for hover and focus-related visual changes.
- 150–200ms for panel expansion, where supported.
- Simple loading spinners for ongoing requests.

Avoid:

- Parallax.
- Large moving backgrounds.
- Animated gradients.
- Continuous decorative motion.
- Simulated agent reasoning.
- Excessive page transitions.

## 11.7 Reduced Motion

Respect the operating system's reduced-motion preference.

When reduced motion is enabled:

- Remove nonessential transitions.
- Avoid animated progress indicators where a static alternative is adequate.
- Preserve all status information through text and static indicators.

---

# 12. Responsive Design

## 12.1 Responsive Philosophy

TrustTrace is primarily a desktop enterprise application.

The interface must remain usable on tablets and mobile devices, but the desktop experience is the primary design target because investigation and evaluation require inspecting structured data.

## 12.2 Breakpoints

| Device | Width | Layout |
|---|---|---|
| Large Desktop | 1440px and above | Full sidebar and multi-column content |
| Desktop | 1024–1439px | Sidebar and adaptive content grid |
| Tablet | 768–1023px | Narrow sidebar or collapsible navigation |
| Mobile | Below 768px | Single-column layout |

## 12.3 Desktop

- Persistent 240px sidebar.
- Multi-column layouts where useful.
- Full-width data tables.
- Separate evidence and execution panels.
- Visible secondary information.

## 12.4 Tablet

- Reduce sidebar width or make navigation collapsible.
- Reduce horizontal content padding.
- Convert complex two-column layouts into stacked sections where necessary.
- Preserve critical metadata.
- Allow horizontal scrolling for tables where unavoidable.

## 12.5 Mobile

- Replace persistent sidebar with a compact navigation drawer.
- Stack all primary content vertically.
- Use full-width action buttons where appropriate.
- Convert complex comparison tables into readable stacked records when practical.
- Keep approval actions easy to identify.
- Keep critical status information visible.

Mobile must prioritize reading investigation results and reviewing approval requests rather than performing complex evaluation analysis.

## 12.6 Responsive Data Tables

For narrow screens:

- Preserve essential columns.
- Hide secondary columns only when their information remains accessible elsewhere.
- Allow horizontal scrolling where necessary.
- Avoid shrinking text to unreadable sizes.

## 12.7 Responsive Forms

- Use full-width form inputs.
- Stack controls vertically.
- Keep labels above fields.
- Maintain sufficient touch target sizes.
- Avoid side-by-side inputs on narrow screens.

---

# 13. Accessibility Requirements

TrustTrace must follow WCAG 2.1 AA accessibility principles.

## 13.1 Keyboard Accessibility

All primary functionality must be usable through keyboard navigation.

Support:

- Tab navigation.
- Shift + Tab navigation.
- Enter and Space activation.
- Visible focus indicators.
- Logical keyboard navigation order.

## 13.2 Screen Reader Support

- Use semantic headings.
- Associate labels with form inputs.
- Provide meaningful button labels.
- Provide descriptions for status indicators.
- Avoid conveying status through color alone.
- Use accessible names for icons.
- Ensure status changes can be announced appropriately.

## 13.3 Touch Targets

Interactive elements should have a minimum target size of 44 × 44 CSS pixels wherever practical.

## 13.4 Text Readability

- Body text should generally be at least 14px on desktop.
- Avoid excessively muted text.
- Maintain appropriate line height.
- Do not rely on color to distinguish similar text values.
- Use sufficient spacing between adjacent controls.

## 13.5 Data Accessibility

- Tables must have identifiable column headers.
- Numerical data must have clear labels and units.
- Monetary values must display their currency.
- Chart information must have a textual alternative.
- IDs must be selectable and copyable.

## 13.6 Error Accessibility

- Form errors must be associated with their fields.
- Error messages must identify the issue.
- Loading states must communicate their meaning.
- Successful actions must be announced appropriately.
- Focus must move logically after modal interactions.

## 13.7 Accessibility Validation

The implementation should be reviewed using:

- Keyboard-only navigation.
- Browser zoom up to 200%.
- Screen reader checks.
- Automated accessibility testing where supported.
- Color contrast verification.

---

# 14. Iconography and Visual Assets

## 14.1 Icon System

Use Lucide-style line icons.

All icons must use consistent:

- Stroke weight.
- Visual scale.
- Alignment.
- Color treatment.

Recommended icon meanings:

| Context | Icon concept |
|---|---|
| Dashboard | Layout dashboard |
| Investigations | Search or clipboard |
| Evaluations | Chart or activity |
| Evidence | File text |
| Invoice | Receipt |
| Purchase order | Clipboard list |
| Vendor | Building |
| Policies | Book open |
| Tool execution | Wrench |
| Approval | Shield check |
| Error | Alert triangle |
| Completed | Circle check |
| Pending | Clock |
| Search | Search |
| Settings | Settings |

Icons must support text labels rather than replace important terminology.

## 14.2 Illustration Policy

The MVP does not require decorative illustrations or promotional imagery.

The interface should primarily use typography, structured data, icons and information hierarchy.

---

# 15. Technical UI Implementation Guidance

## 15.1 Design and Framework Compatibility

The PRD specifies Streamlit as the initial interface framework.

The implementation should use native Streamlit components where they can satisfy the design requirements.

Custom UI components should be introduced only when a core interaction cannot be implemented clearly with the available framework capabilities.

Avoid building an unnecessarily complex frontend architecture for the MVP.

## 15.2 Reusable Design Tokens

The following properties must be centralized and reused:

- Primary and semantic colors.
- Background and surface colors.
- Typography sizes and weights.
- Spacing values.
- Border colors and radii.
- Button heights.
- Input heights.
- Standard content widths.
- Sidebar dimensions.

Individual pages must not introduce unrelated styling values.

## 15.3 Component Reuse

Shared components should be used for:

- Page headers.
- Status badges.
- Metric cards.
- Data tables.
- Evidence cards.
- Tool execution records.
- Decision panels.
- Approval panels.
- Alerts.
- Empty states.
- Loading indicators.

If a component appears more than once, its styling and behavior should remain consistent.

## 15.4 State-Driven UI

The interface must reflect the actual persisted application state.

Examples:

- `RUNNING` displays execution progress.
- `WAITING_FOR_APPROVAL` displays the approval panel.
- `COMPLETED` displays the final report.
- `FAILED` displays the failure details.
- `PAUSED` displays recovery information.

Do not infer the current state from presentation logic alone.

## 15.5 Data Presentation

All data must be displayed with appropriate formatting.

- Currency amounts: include currency symbols or codes.
- Timestamps: use a consistent readable date and time format.
- IDs: monospace.
- Percentages: include percentage signs.
- Missing values: explicitly show `Not available` or `Not retrieved`.
- Failed retrievals: distinguish from records that do not exist.
- Zero values: distinguish from missing values.

---

# 16. UX Writing and Content Guidelines

## 16.1 Tone

Use language that is:

- Direct.
- Precise.
- Neutral.
- Professional.
- Easy to understand.

Avoid promotional claims and excessive conversational language.

## 16.2 Status Wording

Prefer clear descriptions.

| Avoid | Prefer |
|---|---|
| AI is thinking | Planning investigation |
| Magic complete | Investigation completed |
| Something went wrong | Purchase order retrieval failed |
| Looks good | Evidence verified |
| AI confidence: 99% | Evidence completeness: 8 of 8 required items |
| Almost done | Policy evaluation in progress |

The interface must describe what the system actually knows or is doing.

## 16.3 Decision Wording

Every final decision should communicate:

1. What was identified.
2. Which records support the finding.
3. Which policy or calculation applies.
4. What remains uncertain.
5. What action is recommended.

Avoid presenting recommendations as verified business facts.

---

# 17. Design Acceptance Criteria

The design implementation is accepted when the following conditions are met.

## Visual Consistency

- [ ] All pages use the shared color palette.
- [ ] Typography follows the defined type scale.
- [ ] Spacing follows the common spacing system.
- [ ] Sidebar navigation remains consistent.
- [ ] Shared components use consistent styling.
- [ ] Semantic colors are used consistently.
- [ ] Decorative gradients and unnecessary visual effects are absent.

## Usability

- [ ] Users can initiate an investigation easily.
- [ ] Users can identify the current investigation status.
- [ ] Users can inspect the agent's investigation plan.
- [ ] Users can inspect tool execution details.
- [ ] Users can access supporting evidence.
- [ ] Users can distinguish findings from recommendations.
- [ ] Users can identify pending approval requirements.
- [ ] Users can inspect evaluation results.
- [ ] Error messages explain the issue and possible recovery.

## Functional State Presentation

- [ ] Loading states are defined for every major workflow.
- [ ] Empty states provide a meaningful next action.
- [ ] Error states communicate actual failures.
- [ ] Investigation states reflect persisted backend values.
- [ ] Approval states distinguish approved from executed.
- [ ] Evaluation results distinguish completed runs from incomplete runs.

## Responsive Behavior

- [ ] Desktop layouts work at 1440px and above.
- [ ] Desktop layouts adapt at 1024px.
- [ ] Tablet layouts remain usable.
- [ ] Mobile layouts stack content appropriately.
- [ ] Tables remain readable on smaller screens.
- [ ] Forms remain usable on touch devices.

## Accessibility

- [ ] Interactive elements support keyboard navigation.
- [ ] Focus indicators remain visible.
- [ ] Text contrast meets WCAG 2.1 AA.
- [ ] Status is not communicated through color alone.
- [ ] Inputs have accessible labels.
- [ ] Tables have clear headers.
- [ ] Charts provide accessible textual information.
- [ ] Reduced-motion preferences are respected.

---

# 18. Final Design Direction

TrustTrace must look and behave like a professional enterprise investigation system.

The interface should prioritize evidence, decisions, execution visibility, and controlled actions.

Every visual element must serve a clear purpose.

The dashboard should help users understand the operational state of the system. The investigation workspace should make agent execution observable. The results screen should make findings and their supporting evidence easy to verify. The approval interface should make consequential actions explicit. The evaluation dashboard should make agent reliability measurable.

**The central design principle is simple: make the agent's work inspectable, its decisions understandable, and its actions controllable.**

This document is the single source of truth for TrustTrace's visual language, reusable components, interaction patterns, responsive behavior and accessibility requirements.