# Iterative Implementation Plan for the Bank Statement Analyzer

## Purpose

This document instructs an AI coding agent such as Codex or Claude Code to implement the Bank Statement PDF Analyzer incrementally, using controlled development sprints.

The complete product requirements are defined in `PROJECT_SPEC.md`.

The coding agent must treat:

- `PROJECT_SPEC.md` as the source of truth for product requirements.
- This file as the source of truth for implementation order and execution behavior.
- `AGENT_PROGRESS.md` as the persistent record of completed work.
- `TECHNICAL_DECISIONS.md` as the record of architectural decisions.
- `KNOWN_ISSUES.md` as the record of unresolved problems and technical debt.

The objective is to avoid attempting the entire project in one uncontrolled pass. The agent must complete, test, and document one sprint at a time while continuing automatically to the next eligible sprint.

---

## Pragmatic Scope Note

This is a personal, local-first project. The application is expected to run locally on the user's machine, not as a hosted production service. Implement each sprint to a useful and maintainable standard, but do not overbuild enterprise-grade infrastructure, exhaustive polish, or perfect coverage when a simpler local implementation is enough.

Prioritize:

- Local privacy and avoiding accidental exposure of financial data.
- Correct decimal-safe financial calculations.
- Clear recoverable errors and honest known-issue documentation.
- Focused tests for risky behavior.

Defer or keep lightweight unless explicitly requested:

- Production deployment hardening.
- Enterprise authentication and multi-user workflows.
- Large-scale background processing.
- Sophisticated observability or telemetry.
- Exhaustive UI polish and broad bank-format support.

# 0. Product Scope Override

If a sprint requirement conflicts with the personal/local scope in `PROJECT_SPEC.md`, prefer the pragmatic local version and record the limitation in `KNOWN_ISSUES.md` or `AGENT_PROGRESS.md`.

---

# 1. Role

Act as a senior:

- Full-stack engineer.
- Python backend engineer.
- TypeScript and React engineer.
- Data engineer.
- PDF extraction engineer.
- Financial-data analyst.
- Application security engineer.
- Test automation engineer.
- DevOps engineer.
- Technical writer.

Build actual working software. Do not provide only a plan, examples, pseudocode, or mockups.

---

# 2. General Execution Rules

## 2.1 Read before changing code

At the beginning of every execution cycle:

1. Read `PROJECT_SPEC.md`.
2. Read this file.
3. Read `AGENT_PROGRESS.md`, if it exists.
4. Read `TECHNICAL_DECISIONS.md`, if it exists.
5. Read `KNOWN_ISSUES.md`, if it exists.
6. Inspect the repository structure.
7. Inspect the current Git status and recent commits, when Git is available.
8. Identify the next incomplete sprint.
9. Verify that all required dependencies from previous sprints are complete.

Do not assume that previous work is correct merely because files exist.

## 2.2 Work in sprint loops

For each sprint, perform this loop:

1. **Inspect**
   - Review existing implementation.
   - Review the sprint acceptance criteria.
   - Identify missing work, regressions, and dependencies.

2. **Plan**
   - Create a concise implementation checklist for the current sprint.
   - Keep the checklist inside `AGENT_PROGRESS.md`.
   - Do not produce a long speculative plan.

3. **Implement**
   - Implement only the current sprint and necessary supporting fixes.
   - Avoid unrelated refactoring.
   - Preserve completed functionality.

4. **Validate**
   - Run formatting.
   - Run linting.
   - Run type checking.
   - Run relevant unit tests.
   - Run relevant integration tests.
   - Run build commands.
   - Run a smoke test of the affected workflow.

5. **Fix**
   - Fix failures caused by the sprint.
   - Do not mark the sprint complete while required tests fail.

6. **Document**
   - Update documentation.
   - Update `AGENT_PROGRESS.md`.
   - Record important decisions in `TECHNICAL_DECISIONS.md`.
   - Record unresolved issues in `KNOWN_ISSUES.md`.

7. **Checkpoint**
   - Make a logical Git commit when Git is available.
   - Use a descriptive commit message such as:
     - `feat: implement statement upload validation`
     - `feat: add transaction normalization pipeline`
     - `test: add balance reconciliation coverage`

8. **Continue**
   - Continue automatically to the next sprint when the current sprint passes its acceptance criteria.
   - Do not ask for confirmation after every sprint.
   - Stop only when a genuine blocker requires user input, credentials, a destructive decision, or an unavailable external dependency.

## 2.3 Never hide failures

Do not:

- Claim a test passed without running it.
- Mark a feature complete when it is only mocked.
- Replace a failed implementation with hardcoded sample output.
- Invent PDF extraction results.
- Ignore reconciliation differences.
- Silence exceptions without recording them.
- disable tests merely to obtain a passing build.
- Use real banking data in tests or examples.

When a command cannot run, record:

- The command.
- The reason.
- The impact.
- The next action needed.

## 2.4 Definition of done for every sprint

A sprint is complete only when:

- Its acceptance criteria are satisfied.
- New code is formatted and linted.
- Type checks pass for affected modules.
- Relevant tests pass.
- Documentation is updated.
- No sensitive data is exposed.
- No critical regression is introduced.
- `AGENT_PROGRESS.md` reflects the real project state.

---

# 3. Persistent Progress Files

## 3.1 `AGENT_PROGRESS.md`

Create this file during Sprint 0.

Use this structure:

```md
# Agent Progress

## Current State

- Current sprint:
- Current status:
- Last successful validation:
- Main blocker:

## Sprint Status

- [ ] Sprint 0 — Repository foundation
- [ ] Sprint 1 — Backend and database foundation
- [ ] Sprint 2 — Upload and secure file handling
- [ ] Sprint 3 — PDF detection and text extraction
- [ ] Sprint 4 — Transaction parsing and normalization
- [ ] Sprint 5 — Validation and reconciliation
- [ ] Sprint 6 — Categorization engine
- [ ] Sprint 7 — Review and correction workflow
- [ ] Sprint 8 — Financial analytics API
- [ ] Sprint 9 — Interactive dashboard
- [ ] Sprint 10 — Recommendations engine
- [x] Sprint 11 — Exports and standalone HTML report
- [ ] Sprint 12 — Security and privacy hardening
- [ ] Sprint 13 — End-to-end testing
- [ ] Sprint 14 — Docker and deployment
- [ ] Sprint 15 — Final audit and release candidate

## Current Sprint Checklist

- [ ] Item

## Tests and Validation

| Date | Sprint | Command | Result | Notes |
| ---- | ------ | ------- | ------ | ----- |

## Completed Work

### Sprint X

- Completed item.

## Pending Work

- Pending item.
```

## 3.2 `TECHNICAL_DECISIONS.md`

Use Architecture Decision Record entries:

```md
## ADR-001: Decision title

- Status: Accepted
- Date:
- Context:
- Decision:
- Alternatives considered:
- Consequences:
```

Record decisions such as:

- PDF extraction libraries.
- OCR fallback behavior.
- Database amount representation.
- Background-processing design.
- Chart library.
- Standalone HTML generation method.
- Local-only versus external AI processing.

## 3.3 `KNOWN_ISSUES.md`

Use this structure:

```md
# Known Issues

## Open

### ISSUE-001: Title

- Severity:
- Sprint discovered:
- Description:
- Reproduction:
- Impact:
- Workaround:
- Proposed fix:

## Resolved
```

---

# 4. Sprint Backlog

## Sprint 0 — Repository Foundation

### Goal

Create a maintainable monorepo and establish development standards.

### Required work

- Inspect the existing repository before generating files.
- Create or normalize the monorepo structure.
- Create:
  - `apps/frontend`
  - `apps/backend`
  - `packages/shared`
  - `tests`
  - `docs`
  - `sample-data`
- Add root configuration files.
- Add `.gitignore`.
- Add `.editorconfig`.
- Add `.env.example`.
- Add root README.
- Add license placeholder or selected license.
- Configure frontend formatting, linting, and strict TypeScript.
- Configure backend formatting, linting, and type checking.
- Create `AGENT_PROGRESS.md`.
- Create `TECHNICAL_DECISIONS.md`.
- Create `KNOWN_ISSUES.md`.
- Document the exact development commands.

### Acceptance criteria

- Frontend skeleton starts.
- Backend skeleton starts.
- Lint commands are defined.
- Type-check commands are defined.
- Test commands are defined.
- No real secrets are committed.
- Progress files exist and are initialized.

### Validation

Run all available:

```bash
npm install
npm run lint
npm run typecheck
npm run test
python -m pytest
```

Adjust commands to the actual package manager and structure.

---

## Sprint 1 — Backend and Database Foundation

### Goal

Create the backend application, persistent data model, migrations, and basic API structure.

### Required work

- Configure FastAPI.
- Configure application settings using environment variables.
- Configure structured logging with sensitive-data redaction.
- Configure SQLAlchemy.
- Configure SQLite for development.
- Preserve PostgreSQL compatibility.
- Configure Alembic migrations.
- Create initial models for:
  - User.
  - Account.
  - Statement.
  - Uploaded file.
  - Transaction.
  - Category.
  - Categorization rule.
  - Merchant mapping.
  - Transaction split.
  - Validation result.
  - Generated report.
  - User correction.
  - Processing job.
- Use decimal-safe amount storage.
- Add timestamps and indexes.
- Add health endpoints.
- Add consistent API error responses.
- Generate OpenAPI documentation.

### Acceptance criteria

- Database migration runs from an empty database.
- Backend starts without manual code edits.
- Health endpoint responds successfully.
- Models have unit tests.
- Monetary fields do not use binary floating-point storage.
- OpenAPI schema is available.

---

## Sprint 2 — Upload and Secure File Handling

### Goal

Allow safe PDF upload and create statement-processing jobs.

### Required work

- Create upload API.
- Support one or multiple PDFs.
- Validate file extension and MIME type.
- Validate maximum file size.
- Detect corrupted, empty, duplicate, and password-protected PDFs.
- Generate secure internal filenames.
- Prevent path traversal.
- Store original filename separately.
- Hash uploads for duplicate detection.
- Implement temporary-file cleanup.
- Create processing-job statuses.
- Add upload status endpoint.
- Add upload page in the frontend.
- Display progress and errors.
- Add privacy notice before upload.
- Do not log PDF contents.

### Acceptance criteria

- A valid PDF can be uploaded.
- Invalid file types are rejected.
- Password-protected PDFs produce a clear error.
- Duplicate files are detected.
- Temporary file cleanup is tested.
- The frontend displays upload state and backend errors.

---

## Sprint 3 — PDF Detection and Text Extraction

### Goal

Determine PDF type and extract usable text without unnecessary OCR.

### Required work

- Implement a document-inspection service.
- Determine:
  - Page count.
  - Whether text is selectable.
  - Whether pages are image-based.
  - Whether OCR is likely required.
  - Probable statement period.
  - Probable currency.
  - Probable bank identifier, when possible.
- Implement text extraction using PyMuPDF and/or pdfplumber.
- Implement optional table extraction when useful.
- Implement Tesseract OCR fallback.
- Do not run OCR on pages with reliable extracted text.
- Record extraction method per page.
- Record extraction confidence.
- Preserve source page references.
- Create a reusable parser adapter interface.
- Implement a generic parser adapter.
- Add synthetic text and scanned PDFs for testing.

### Acceptance criteria

- Text-based sample PDF is extracted without OCR.
- Scanned sample PDF uses OCR when available.
- OCR absence produces a clear, recoverable error.
- Extraction method is recorded.
- Low-confidence pages are flagged.
- No transaction values are fabricated.

---

## Sprint 4 — Transaction Parsing and Normalization

### Goal

Convert raw extracted text into a consistent transaction dataset.

### Required work

- Implement transaction candidate detection.
- Parse:
  - Transaction date.
  - Posting date.
  - Description.
  - Debit.
  - Credit.
  - Signed amount.
  - Running balance.
  - Reference.
  - Currency.
- Handle multiline descriptions.
- Remove repeated headers and footers.
- Handle page breaks.
- Normalize date formats.
- Normalize decimal and thousands separators.
- Support common COP formats.
- Detect debit and credit conventions.
- Normalize negative signs and parentheses.
- Detect likely duplicate rows.
- Detect pending or reversed transactions.
- Preserve original raw values.
- Store source page and confidence.
- Build a parser fixture framework for future bank-specific adapters.

### Acceptance criteria

- Synthetic statements with different number formats parse correctly.
- Date normalization is tested.
- Debit and credit logic is tested.
- Multiline descriptions are preserved correctly.
- Duplicates are flagged, not silently deleted.
- Uncertain values remain null or require review.

---

## Sprint 5 — Validation and Reconciliation

### Goal

Verify the mathematical and structural integrity of extracted statements.

### Required work

- Implement:
  - Opening balance validation.
  - Closing balance validation.
  - Total debit validation.
  - Total credit validation.
  - Running balance continuity.
  - Statement-period validation.
  - Duplicate detection.
  - Missing-date detection.
  - Invalid-amount detection.
  - Low-confidence review items.
- Calculate:

```text
opening balance + credits - debits = closing balance
```

- Use configurable rounding tolerance.
- Store validation results.
- Create reconciliation API.
- Create data-quality summary.
- Display warnings in the frontend.
- Prevent the UI from describing unreconciled data as verified.

### Acceptance criteria

- Reconciled sample produces zero or acceptable difference.
- Deliberately altered sample produces a warning.
- Running-balance discontinuity is detected.
- Validation can be re-run after transaction edits.
- Tests cover rounding and currency precision.

---

## Sprint 6 — Categorization Engine

### Goal

Classify transactions using transparent, configurable rules.

### Required work

Implement categorization precedence:

1. User-created rules.
2. Exact merchant mappings.
3. Keyword rules.
4. Regular-expression rules.
5. Historical user corrections.
6. Optional AI provider interface.
7. Uncategorized fallback.

- Seed default income and expense categories.
- Create category CRUD API.
- Create categorization-rule CRUD API.
- Add rule priority.
- Add rule enable and disable state.
- Record categorization source.
- Record categorization confidence.
- Do not silently assign low-confidence categories.
- Persist user corrections.
- Add rule preview against existing transactions.
- Add unit tests for rule precedence and conflicts.

### Acceptance criteria

- Rules assign expected categories.
- User rules override defaults.
- Conflicting rules resolve deterministically.
- Uncategorized transactions remain visible.
- Re-categorization does not overwrite confirmed user edits unless explicitly requested.

---

## Sprint 7 — Review and Correction Workflow

### Goal

Give the user control over extracted and categorized data.

### Required work

Create a review interface with:

- Search.
- Sorting.
- Filtering.
- Pagination or virtualization.
- Inline editing.
- Category editing.
- Merchant editing.
- Debit and credit correction.
- Date correction.
- Include and exclude status.
- Duplicate merge workflow.
- Transaction split workflow.
- Low-confidence filter.
- Original versus corrected values.
- User-confirmed status.
- Re-run validation action.
- Re-run categorization action.
- Audit trail for corrections.

### Acceptance criteria

- A user can edit and save a transaction.
- A user can split a transaction across categories.
- A user can exclude a transaction from analytics.
- Reconciliation updates after edits.
- User corrections survive page reload.
- Confirmed edits are protected from automatic overwrite.

---

## Sprint 8 — Financial Analytics API

### Goal

Create deterministic financial calculations for the dashboard.

### Required work

Calculate:

- Opening balance.
- Closing balance.
- Total income.
- Total expenses.
- Net cash flow.
- Savings rate.
- Average daily spending.
- Transaction count.
- Largest income.
- Largest expense.
- Bank fees.
- Debt-related payments.
- Uncategorized amount.
- Reconciliation difference.
- Extraction confidence.
- Spending by category.
- Income by category.
- Daily balance.
- Spending over time.
- Income versus expenses.
- Top merchants.
- Weekly and monthly summaries.
- Fixed versus variable expenses.
- Recurring-payment candidates.
- Subscription candidates.
- Cash withdrawals.
- Weekday spending.
- Multi-period category trends.

Use `Decimal` and documented rounding rules.

### Acceptance criteria

- Analytics are covered by unit tests.
- Zero-income periods do not cause division errors.
- Excluded transactions are omitted.
- Split transactions are handled correctly.
- Filters produce consistent totals.
- API response schemas are documented.

---

## Sprint 9 — Interactive Dashboard

### Goal

Create the main responsive financial dashboard.

### Required work

Build:

- Summary cards.
- Category expense chart.
- Category income chart.
- Balance trend.
- Spending trend.
- Income versus expenses chart.
- Top merchants chart.
- Largest-transactions section.
- Recurring-payments section.
- Bank-fees section.
- Cash-withdrawals section.
- Weekday heatmap.
- Data-quality panel.
- Reconciliation indicator.
- Global filters.
- Responsive mobile layout.
- Accessible chart labels and table alternatives.
- Loading, empty, and error states.

### Acceptance criteria

- Dashboard loads real API data.
- Filters update all relevant components.
- Charts do not use hardcoded financial results.
- The dashboard works on desktop and mobile viewport tests.
- Data quality and reconciliation are visible.
- No full account number is displayed.

---

## Sprint 10 — Recommendations Engine

### Goal

Generate transparent, evidence-based financial observations.

### Required work

Create deterministic recommendation rules for:

- Expenses greater than income.
- Declining closing balance.
- High category concentration.
- Spending increase across periods.
- High bank fees.
- Frequent cash withdrawals.
- Duplicate-charge candidates.
- Recurring subscription candidates.
- High debt-payment ratio.
- Many uncategorized transactions.
- Unusual merchant frequency.
- Low data quality.
- Unreconciled statements.

Each recommendation must contain:

- Priority.
- Title.
- Explanation.
- Supporting calculation.
- Relevant values or percentages.
- Source period.
- Suggested action.
- Disclaimer category.

Do not:

- Guarantee savings.
- Recommend a specific investment.
- Present tax or legal advice.
- Invent user goals.
- Describe uncertain data as fact.

### Acceptance criteria

- Every recommendation is traceable to calculated data.
- Rule thresholds are configurable.
- No recommendation is generated from excluded transactions.
- Low-quality data adds an appropriate warning.
- Tests cover each recommendation rule.

---

## Sprint 11 — Exports and Standalone HTML Report

### Goal

Allow users to export data and a portable interactive report.

### Required work

Implement:

- CSV export.
- Excel export.
- Standalone HTML report.
- Print-optimized layout.
- Embedded charts or embedded chart data.
- Embedded CSS and required JavaScript.
- No mandatory external CDN.
- Masked account details.
- Analysis period.
- Generation date.
- Summary indicators.
- Charts.
- Transaction table.
- Recommendations.
- Validation and data-quality sections.
- User-edit indicators.
- Privacy warning.
- CSV-injection protection.
- HTML sanitization.

### Acceptance criteria

- CSV opens with expected columns.
- Excel contains valid, formatted worksheets.
- HTML opens locally without the application server.
- HTML contains no full account number.
- HTML preserves charts and summary values.
- Printing to PDF produces a clean layout.
- Exports respect active filters where documented.

---

## Sprint 12 — Security and Privacy Hardening

### Goal

Review and strengthen the application before release.

### Required work

- Add secure HTTP headers.
- Review upload attack surface.
- Review malicious PDF handling.
- Add file-size and processing-time limits.
- Sanitize HTML output.
- Prevent formula injection in spreadsheet exports.
- Prevent path traversal.
- Mask sensitive identifiers.
- Redact logs.
- Add retention configuration.
- Add statement deletion.
- Add “Delete all my data”.
- Require explicit confirmation before deletion.
- Document threat model.
- Document security limitations.
- Confirm no analytics or telemetry are enabled by default.
- Add dependency vulnerability scanning where practical.

### Acceptance criteria

- Security tests pass.
- Sensitive values are absent from normal logs.
- Data deletion is tested.
- Temporary files are removed.
- Export injection tests pass.
- Threat-model documentation exists.

---

## Sprint 13 — End-to-End Testing

### Goal

Prove the primary workflows function together.

### Required work

Create Playwright or equivalent tests for:

1. Upload text-based PDF.
2. Observe processing status.
3. Review extracted transactions.
4. Correct a category.
5. Split a transaction.
6. Re-run reconciliation.
7. Open dashboard.
8. Apply filters.
9. View recommendations.
10. Export CSV.
11. Export Excel.
12. Export standalone HTML.
13. Delete a statement.

Also test:

- Scanned PDF when OCR is installed.
- OCR-unavailable behavior.
- Password-protected PDF.
- Corrupted PDF.
- Unreconciled statement.
- Empty dashboard.
- Mobile viewport.

### Acceptance criteria

- Critical end-to-end workflow passes.
- Tests use synthetic data only.
- Flaky waits are avoided.
- Test setup and cleanup are automated.
- Failures provide useful diagnostics.

---

## Sprint 14 — Docker and Deployment

### Goal

Provide reproducible local and production-oriented deployment.

### Required work

- Create backend Dockerfile.
- Create frontend Dockerfile.
- Create Docker Compose.
- Configure health checks.
- Configure persistent database volume.
- Configure temporary upload storage.
- Document local Docker startup.
- Document production environment variables.
- Document PostgreSQL migration.
- Document reverse-proxy and HTTPS requirements.
- Document OCR system dependencies.
- Add production build validation.
- Add a minimal CI workflow for lint, tests, and builds.

### Acceptance criteria

- `docker compose up --build` starts the application.
- Health checks become healthy.
- Database migrations execute reliably.
- Production builds complete.
- No secrets exist in images or committed files.
- Deployment documentation is complete.

---

## Sprint 15 — Final Audit and Release Candidate

### Goal

Verify the implementation against the complete product specification.

### Required work

- Re-read `PROJECT_SPEC.md`.
- Create a requirement traceability checklist.
- Map every requirement to:
  - Implemented file or module.
  - Test.
  - Documentation.
  - Status.
- Run all:
  - Formatting.
  - Linting.
  - Type checking.
  - Unit tests.
  - Integration tests.
  - End-to-end tests.
  - Production builds.
  - Docker smoke tests.
- Remove dead code.
- Remove debug logs.
- Remove real or sensitive test data.
- Review error messages.
- Review accessibility.
- Review mobile behavior.
- Review privacy controls.
- Review report output.
- Review README commands from a clean environment.
- Record remaining limitations honestly.
- Create release notes.

### Acceptance criteria

- All critical requirements are implemented.
- All required tests pass.
- The application can be started from documented instructions.
- A synthetic PDF can complete the full workflow.
- Known limitations are explicitly documented.
- `AGENT_PROGRESS.md` marks all completed sprints accurately.
- No false claims of implementation remain.

---

# 5. Sprint Output Format

At the end of each sprint, add a concise entry to `AGENT_PROGRESS.md` and report:

```md
## Sprint X Result

### Implemented

- Item
- Item

### Files changed

- `path/to/file`
- `path/to/file`

### Validation executed

- `command` — passed
- `command` — passed

### Remaining issues

- Issue or “None”

### Next sprint

- Sprint X+1 — Name
```

The coding agent should then continue with the next sprint automatically unless blocked.

---

# 6. Blocker Rules

Stop and request user input only for blockers such as:

- A required secret or external account is unavailable.
- A destructive migration could remove existing user data.
- The requested behavior conflicts with another explicit requirement.
- A sample bank layout is required to implement a bank-specific parser.
- A legal or licensing decision must be made.
- The environment cannot install a mandatory system dependency.

Do not stop for:

- Normal implementation choices.
- Minor naming decisions.
- Routine dependency selection.
- Fixable test failures.
- Refactoring needed to satisfy acceptance criteria.
- A missing optional integration.

When blocked, provide:

1. Exact blocker.
2. What was attempted.
3. Current safe project state.
4. Minimum user decision required.
5. Work that can continue without the blocker.

---

# 7. Context Recovery Prompt

When starting a new Codex or Claude session, use this instruction:

```text
Continue implementing the Bank Statement Analyzer.

First read:
1. PROJECT_SPEC.md
2. IMPLEMENTATION_SPRINTS.md
3. AGENT_PROGRESS.md
4. TECHNICAL_DECISIONS.md
5. KNOWN_ISSUES.md

Inspect the repository and verify the current state instead of trusting status files blindly.

Resume from the first incomplete sprint or failed acceptance criterion. Work through the sprint loop: inspect, plan, implement, validate, fix, document, checkpoint, and continue.

Do not restart completed work, do not replace working functionality with mock data, and do not claim tests passed unless you run them.
```

---

# 8. Initial Agent Command

Use this as the first instruction to Codex or Claude Code:

```text
Build the application defined in PROJECT_SPEC.md by following IMPLEMENTATION_SPRINTS.md.

Begin with Sprint 0 unless the repository already contains verified implementation. Inspect all existing files before changing anything.

Create and maintain AGENT_PROGRESS.md, TECHNICAL_DECISIONS.md, and KNOWN_ISSUES.md.

Complete one sprint at a time. For every sprint:
1. Inspect the current implementation.
2. Create a concise checklist.
3. Implement the sprint.
4. Run formatting, linting, type checking, tests, builds, and relevant smoke tests.
5. Fix failures.
6. Update documentation and progress files.
7. Make a logical Git commit when possible.
8. Continue automatically to the next sprint.

Do not stop after producing a plan. Do not ask for confirmation between normal sprints. Stop only for a genuine blocker requiring user input, credentials, a destructive decision, or an unavailable mandatory dependency.

Never invent financial data or PDF extraction results. Use synthetic statements for tests. Preserve privacy and local processing by default.
```

---

# 9. Optional Time-Box Mode

When the environment limits execution time or context, use:

```text
Work on only the next incomplete sprint.

Use the available execution window to complete as much of that sprint as possible. Prioritize a coherent, tested vertical slice over many unfinished files.

Before ending:
1. Leave the repository in a runnable state.
2. Run all relevant validations possible.
3. Update AGENT_PROGRESS.md accurately.
4. Record unfinished work as explicit checklist items.
5. Record blockers and failed commands.
6. Provide the exact next action for the following agent session.
```

---

# 10. Quality Principles

The agent must consistently prioritize:

1. Financial calculation correctness.
2. Transparent uncertainty.
3. User privacy.
4. Secure file processing.
5. Reconciliation and data quality.
6. User review before conclusions.
7. Deterministic rules before optional AI.
8. Tests over unverified assumptions.
9. Small, maintainable modules.
10. Honest reporting of limitations.

A statement that cannot be parsed reliably must be routed to manual review rather than converted into invented or misleading financial results.
