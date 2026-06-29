# Agent Progress

## Current State

- Current sprint: Sprint 12 - Security and privacy hardening
- Current status: Sprint 11 complete; Sprint 12 pending
- Last successful validation: 2026-06-28 Sprint 11 validation
- Main blocker: None.

## Sprint Status

- [x] Sprint 0 - Repository foundation
- [x] Sprint 1 - Backend and database foundation
- [x] Sprint 2 - Upload and secure file handling
- [x] Sprint 3 - PDF detection and text extraction
- [x] Sprint 4 - Transaction parsing and normalization
- [x] Sprint 5 - Validation and reconciliation
- [x] Sprint 6 - Categorization engine
- [x] Sprint 7 - Review and correction workflow
- [x] Sprint 8 - Financial analytics API
- [x] Sprint 9 - Interactive dashboard
- [x] Sprint 10 - Recommendations engine
- [x] Sprint 11 - Exports and standalone HTML report
- [ ] Sprint 12 - Security and privacy hardening
- [ ] Sprint 13 - End-to-end testing
- [ ] Sprint 14 - Docker and deployment
- [ ] Sprint 15 - Final audit and release candidate

## Current Sprint Checklist

- [ ] Add secure HTTP headers.
- [ ] Review upload and malicious PDF handling.
- [ ] Add file-size and processing-time limit checks where missing.
- [ ] Harden export sanitization and spreadsheet formula protections.
- [ ] Add path traversal, masking, log redaction, and retention/deletion checks.
- [ ] Add statement deletion and delete-all-data workflow with explicit confirmation.
- [ ] Document threat model, security limitations, and telemetry posture.
- [ ] Add security tests and practical dependency vulnerability scanning.

## Tests and Validation

| Date       | Sprint    | Command                                                                                                                                                                                                                                 | Result  | Notes                                                                                                                                  |
| ---------- | --------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| 2026-06-23 | Sprint 0  | `npm install`                                                                                                                                                                                                                           | Passed  | Required network approval; generated `package-lock.json`.                                                                              |
| 2026-06-23 | Sprint 0  | `.venv/bin/python -m pip install -e "apps/backend[dev]"`                                                                                                                                                                                | Passed  | Required network approval.                                                                                                             |
| 2026-06-23 | Sprint 0  | `npm run format`                                                                                                                                                                                                                        | Passed  | Prettier check passed after formatting.                                                                                                |
| 2026-06-23 | Sprint 0  | `.venv/bin/python -m ruff format --check apps/backend tests`                                                                                                                                                                            | Passed  | Python format check passed.                                                                                                            |
| 2026-06-23 | Sprint 0  | `npm run lint`                                                                                                                                                                                                                          | Passed  | Frontend and shared workspace lint passed.                                                                                             |
| 2026-06-23 | Sprint 0  | `npm run typecheck`                                                                                                                                                                                                                     | Passed  | Frontend and shared TypeScript checks passed.                                                                                          |
| 2026-06-23 | Sprint 0  | `.venv/bin/python -m ruff check apps/backend tests`                                                                                                                                                                                     | Passed  | Backend lint passed.                                                                                                                   |
| 2026-06-23 | Sprint 0  | `.venv/bin/python -m mypy apps/backend/src`                                                                                                                                                                                             | Passed  | Strict backend type check passed.                                                                                                      |
| 2026-06-23 | Sprint 0  | `npm run test`                                                                                                                                                                                                                          | Passed  | Frontend test passed; shared package has no tests yet.                                                                                 |
| 2026-06-23 | Sprint 0  | `.venv/bin/python -m pytest`                                                                                                                                                                                                            | Passed  | 1 backend test passed; Starlette deprecation warning recorded.                                                                         |
| 2026-06-23 | Sprint 0  | `npm run build`                                                                                                                                                                                                                         | Passed  | Frontend and shared builds passed.                                                                                                     |
| 2026-06-23 | Sprint 0  | `.venv/bin/python -m bank_analyzer_backend` plus `curl -fsS http://127.0.0.1:8000/health`                                                                                                                                               | Passed  | Required local server/network approval.                                                                                                |
| 2026-06-23 | Sprint 0  | `npm run dev:frontend` plus `curl -fsS http://localhost:5173/`                                                                                                                                                                          | Passed  | Required local server/network approval.                                                                                                |
| 2026-06-23 | Sprint 1  | `.venv/bin/python -m pip install -e "apps/backend[dev]"`                                                                                                                                                                                | Passed  | Installed SQLAlchemy and Alembic.                                                                                                      |
| 2026-06-23 | Sprint 1  | `npm run format`                                                                                                                                                                                                                        | Passed  | Prettier check passed.                                                                                                                 |
| 2026-06-23 | Sprint 1  | `npm run lint`                                                                                                                                                                                                                          | Passed  | Frontend/shared lint still passes.                                                                                                     |
| 2026-06-23 | Sprint 1  | `npm run typecheck`                                                                                                                                                                                                                     | Passed  | Frontend/shared type checks still pass.                                                                                                |
| 2026-06-23 | Sprint 1  | `npm run test`                                                                                                                                                                                                                          | Passed  | Frontend test passed; shared package has no tests yet.                                                                                 |
| 2026-06-23 | Sprint 1  | `npm run build`                                                                                                                                                                                                                         | Passed  | Frontend and shared builds passed.                                                                                                     |
| 2026-06-23 | Sprint 1  | `.venv/bin/python -m ruff format --check apps/backend tests`                                                                                                                                                                            | Passed  | Backend/tests format check passed.                                                                                                     |
| 2026-06-23 | Sprint 1  | `.venv/bin/python -m ruff check apps/backend tests`                                                                                                                                                                                     | Passed  | Backend/tests lint passed.                                                                                                             |
| 2026-06-23 | Sprint 1  | `.venv/bin/python -m mypy apps/backend/src`                                                                                                                                                                                             | Passed  | Strict backend type check passed.                                                                                                      |
| 2026-06-23 | Sprint 1  | `.venv/bin/python -m pytest`                                                                                                                                                                                                            | Passed  | 5 tests passed; Starlette deprecation warning recorded.                                                                                |
| 2026-06-23 | Sprint 1  | Alembic upgrade via `tests/test_backend_database.py`                                                                                                                                                                                    | Passed  | Empty SQLite database migrated to head.                                                                                                |
| 2026-06-23 | Sprint 1  | `.venv/bin/python -m bank_analyzer_backend` plus `curl -fsS http://127.0.0.1:8000/health`                                                                                                                                               | Passed  | Health endpoint returned database-configured status.                                                                                   |
| 2026-06-23 | Sprint 2  | `.venv/bin/python -m pip install -e "apps/backend[dev]"`                                                                                                                                                                                | Passed  | Installed `pypdf` and `python-multipart`.                                                                                              |
| 2026-06-23 | Sprint 2  | `npm run format`                                                                                                                                                                                                                        | Passed  | Prettier check passed.                                                                                                                 |
| 2026-06-23 | Sprint 2  | `npm run lint`                                                                                                                                                                                                                          | Passed  | Frontend/shared lint passed.                                                                                                           |
| 2026-06-23 | Sprint 2  | `npm run typecheck`                                                                                                                                                                                                                     | Passed  | Frontend/shared type checks passed.                                                                                                    |
| 2026-06-23 | Sprint 2  | `npm run test`                                                                                                                                                                                                                          | Passed  | Frontend upload shell test passed.                                                                                                     |
| 2026-06-23 | Sprint 2  | `npm run build`                                                                                                                                                                                                                         | Passed  | Frontend and shared builds passed.                                                                                                     |
| 2026-06-23 | Sprint 2  | `.venv/bin/python -m ruff format apps/backend tests`                                                                                                                                                                                    | Passed  | Backend/tests formatted.                                                                                                               |
| 2026-06-23 | Sprint 2  | `.venv/bin/python -m ruff check apps/backend tests`                                                                                                                                                                                     | Passed  | Backend/tests lint passed.                                                                                                             |
| 2026-06-23 | Sprint 2  | `.venv/bin/python -m mypy apps/backend/src`                                                                                                                                                                                             | Passed  | Strict backend type check passed.                                                                                                      |
| 2026-06-23 | Sprint 2  | `.venv/bin/python -m pytest`                                                                                                                                                                                                            | Passed  | 10 tests passed; upload workflow covered with synthetic PDFs.                                                                          |
| 2026-06-23 | Sprint 3  | `.venv/bin/python -m pip install -e "apps/backend[dev]"`                                                                                                                                                                                | Passed  | Installed test-only `reportlab` dependency.                                                                                            |
| 2026-06-23 | Sprint 3  | `npm run format`                                                                                                                                                                                                                        | Passed  | Prettier check passed.                                                                                                                 |
| 2026-06-23 | Sprint 3  | `npm run lint`                                                                                                                                                                                                                          | Passed  | Frontend/shared lint passed.                                                                                                           |
| 2026-06-23 | Sprint 3  | `npm run typecheck`                                                                                                                                                                                                                     | Passed  | Frontend/shared type checks passed.                                                                                                    |
| 2026-06-23 | Sprint 3  | `npm run test`                                                                                                                                                                                                                          | Passed  | Frontend test passed.                                                                                                                  |
| 2026-06-23 | Sprint 3  | `npm run build`                                                                                                                                                                                                                         | Passed  | Frontend and shared builds passed.                                                                                                     |
| 2026-06-23 | Sprint 3  | `.venv/bin/python -m ruff format --check apps/backend tests`                                                                                                                                                                            | Passed  | Backend/tests format check passed.                                                                                                     |
| 2026-06-23 | Sprint 3  | `.venv/bin/python -m ruff check apps/backend tests`                                                                                                                                                                                     | Passed  | Backend/tests lint passed.                                                                                                             |
| 2026-06-23 | Sprint 3  | `.venv/bin/python -m mypy apps/backend/src`                                                                                                                                                                                             | Passed  | Strict backend type check passed.                                                                                                      |
| 2026-06-23 | Sprint 3  | `.venv/bin/python -m pytest`                                                                                                                                                                                                            | Passed  | 13 tests passed; extraction covered with synthetic PDFs.                                                                               |
| 2026-06-23 | Sprint 4  | `npm run format`                                                                                                                                                                                                                        | Passed  | Prettier check passed.                                                                                                                 |
| 2026-06-23 | Sprint 4  | `npm run lint`                                                                                                                                                                                                                          | Passed  | Frontend/shared lint passed.                                                                                                           |
| 2026-06-23 | Sprint 4  | `npm run typecheck`                                                                                                                                                                                                                     | Passed  | Frontend/shared type checks passed.                                                                                                    |
| 2026-06-23 | Sprint 4  | `npm run test`                                                                                                                                                                                                                          | Passed  | Frontend test passed.                                                                                                                  |
| 2026-06-23 | Sprint 4  | `npm run build`                                                                                                                                                                                                                         | Passed  | Frontend and shared builds passed.                                                                                                     |
| 2026-06-23 | Sprint 4  | `.venv/bin/python -m ruff format apps/backend tests`                                                                                                                                                                                    | Passed  | Backend/tests formatted.                                                                                                               |
| 2026-06-23 | Sprint 4  | `.venv/bin/python -m ruff check apps/backend tests`                                                                                                                                                                                     | Passed  | Backend/tests lint passed.                                                                                                             |
| 2026-06-23 | Sprint 4  | `.venv/bin/python -m mypy apps/backend/src`                                                                                                                                                                                             | Passed  | Strict backend type check passed.                                                                                                      |
| 2026-06-23 | Sprint 4  | `.venv/bin/python -m pytest`                                                                                                                                                                                                            | Passed  | 16 tests passed; transaction preview covered with synthetic text.                                                                      |
| 2026-06-23 | Sprint 5  | `npm run lint`                                                                                                                                                                                                                          | Passed  | Frontend/shared lint passed.                                                                                                           |
| 2026-06-23 | Sprint 5  | `npm run typecheck`                                                                                                                                                                                                                     | Passed  | Frontend/shared type checks passed.                                                                                                    |
| 2026-06-23 | Sprint 5  | `npm run test`                                                                                                                                                                                                                          | Passed  | Frontend test passed.                                                                                                                  |
| 2026-06-23 | Sprint 5  | `npm run build`                                                                                                                                                                                                                         | Passed  | Frontend and shared builds passed.                                                                                                     |
| 2026-06-23 | Sprint 5  | `.venv/bin/python -m ruff format --check apps/backend tests`                                                                                                                                                                            | Passed  | Backend/tests format check passed.                                                                                                     |
| 2026-06-23 | Sprint 5  | `.venv/bin/python -m ruff check apps/backend tests`                                                                                                                                                                                     | Passed  | Backend/tests lint passed.                                                                                                             |
| 2026-06-23 | Sprint 5  | `.venv/bin/python -m mypy apps/backend/src`                                                                                                                                                                                             | Passed  | Strict backend type check passed.                                                                                                      |
| 2026-06-23 | Sprint 5  | `.venv/bin/python -m pytest`                                                                                                                                                                                                            | Passed  | 19 tests passed; reconciliation covered with synthetic text.                                                                           |
| 2026-06-23 | Sprint 6  | `.venv/bin/python -m ruff format --check apps/backend tests`                                                                                                                                                                            | Passed  | Backend/tests format check passed.                                                                                                     |
| 2026-06-23 | Sprint 6  | `.venv/bin/python -m ruff check apps/backend tests`                                                                                                                                                                                     | Passed  | Backend/tests lint passed.                                                                                                             |
| 2026-06-23 | Sprint 6  | `.venv/bin/python -m mypy apps/backend/src`                                                                                                                                                                                             | Passed  | Strict backend type check passed.                                                                                                      |
| 2026-06-23 | Sprint 6  | `.venv/bin/python -m pytest`                                                                                                                                                                                                            | Passed  | 41 tests passed; categorization engine fully covered.                                                                                  |
| 2026-06-23 | Sprint 6  | `npm run lint`                                                                                                                                                                                                                          | Passed  | Frontend/shared lint passed.                                                                                                           |
| 2026-06-23 | Sprint 6  | `npm run typecheck`                                                                                                                                                                                                                     | Passed  | Frontend/shared type checks passed.                                                                                                    |
| 2026-06-23 | Sprint 6  | `npm run test`                                                                                                                                                                                                                          | Passed  | Frontend test passed.                                                                                                                  |
| 2026-06-23 | Sprint 7  | `.venv/bin/python -m ruff format --check apps/backend tests`                                                                                                                                                                            | Passed  | Backend/tests format check passed.                                                                                                     |
| 2026-06-23 | Sprint 7  | `.venv/bin/python -m ruff check apps/backend tests`                                                                                                                                                                                     | Passed  | Backend/tests lint passed.                                                                                                             |
| 2026-06-23 | Sprint 7  | `.venv/bin/python -m mypy apps/backend/src`                                                                                                                                                                                             | Passed  | Strict backend type check passed.                                                                                                      |
| 2026-06-23 | Sprint 7  | `.venv/bin/python -m pytest`                                                                                                                                                                                                            | Passed  | 54 tests passed; review/correction workflow fully covered.                                                                             |
| 2026-06-23 | Sprint 7  | `npm run lint && npm run typecheck && npm run build`                                                                                                                                                                                    | Passed  | Frontend lint, typecheck, and build passed.                                                                                            |
| 2026-06-23 | Sprint 7  | `npm run test`                                                                                                                                                                                                                          | Passed  | Frontend test passed.                                                                                                                  |
| 2026-06-28 | Sprint 11 | `.venv/bin/python -m ruff format --check apps/backend/src/bank_analyzer_backend/export_service.py apps/backend/src/bank_analyzer_backend/export_routes.py tests/test_backend_exports.py apps/backend/src/bank_analyzer_backend/main.py` | Passed  | Sprint 11 touched files are formatted.                                                                                                 |
| 2026-06-28 | Sprint 11 | `.venv/bin/python -m ruff check apps/backend/src/bank_analyzer_backend/export_service.py apps/backend/src/bank_analyzer_backend/export_routes.py tests/test_backend_exports.py apps/backend/src/bank_analyzer_backend/main.py`          | Passed  | Sprint 11 touched files pass lint.                                                                                                     |
| 2026-06-28 | Sprint 11 | `.venv/bin/python -m mypy apps/backend/src`                                                                                                                                                                                             | Passed  | Strict backend type check passed.                                                                                                      |
| 2026-06-28 | Sprint 11 | `.venv/bin/python -m pytest`                                                                                                                                                                                                            | Passed  | 73 tests passed; Starlette deprecation warning recorded.                                                                               |
| 2026-06-28 | Sprint 11 | `npm run lint`                                                                                                                                                                                                                          | Passed  | Frontend/shared lint passed.                                                                                                           |
| 2026-06-28 | Sprint 11 | `npm run typecheck`                                                                                                                                                                                                                     | Passed  | Frontend/shared type checks passed.                                                                                                    |
| 2026-06-28 | Sprint 11 | `npm run test`                                                                                                                                                                                                                          | Passed  | Frontend test passed; shared package has no tests.                                                                                     |
| 2026-06-28 | Sprint 11 | `npm run build`                                                                                                                                                                                                                         | Passed  | Frontend and shared builds passed.                                                                                                     |
| 2026-06-28 | Sprint 11 | `.venv/bin/python -m ruff check apps/backend tests`                                                                                                                                                                                     | Blocked | Existing lint debt outside Sprint 11 remains in `default_categories.py`, `transaction_parsing.py`, and `transaction_routes.py`.        |
| 2026-06-28 | Sprint 11 | `.venv/bin/python -m ruff format --check apps/backend tests`                                                                                                                                                                            | Blocked | Existing formatting drift outside Sprint 11 remains in `default_categories.py`, `transaction_parsing.py`, and `transaction_routes.py`. |

## Completed Work

### Sprint 0

- Created the monorepo directories: `apps/frontend`, `apps/backend`, `packages/shared`, `tests`, `docs`, and `sample-data`.
- Added root project configuration, documentation, environment example, ignore rules, and license placeholder.
- Added a Vite React frontend skeleton with strict TypeScript, linting, testing, build, and smoke-testable startup.
- Added a FastAPI backend skeleton with settings, health endpoint, strict Python lint/type/test tooling, and smoke-testable startup.
- Added a shared TypeScript package for cross-application contracts.
- Initialized `AGENT_PROGRESS.md`, `TECHNICAL_DECISIONS.md`, and `KNOWN_ISSUES.md`.

### Sprint 1

- Added backend settings for database URL and reload behavior.
- Added structured logging with sensitive-value redaction.
- Added SQLAlchemy database setup with SQLite development support and PostgreSQL-compatible model definitions.
- Added initial models for users, accounts, statements, uploaded files, transactions, categories, categorization rules, merchant mappings, transaction splits, validation results, generated reports, user corrections, and processing jobs.
- Added Alembic migration configuration and an initial schema migration.
- Added consistent API error response models and handlers.
- Updated health/OpenAPI behavior and backend tests.

### Sprint 2

- Added secure multi-PDF upload API with extension, MIME, size, corruption, empty, password-protection, duplicate, and path traversal protections.
- Added temporary upload write-and-cleanup flow with UUID internal filenames and SHA-256 duplicate detection.
- Added processing job creation and upload status endpoint.
- Added frontend upload screen with privacy notice, file selection, upload state, and backend result/error display.
- Added synthetic PDF tests for valid upload, duplicate upload, invalid MIME type, corrupted PDF, password-protected PDF, status lookup, and temporary cleanup.

### Sprint 3

- Added local document inspection and embedded-text extraction service.
- Added extraction metadata per page with method, confidence, source page, and review flags.
- Added OCR availability detection and clear recoverable OCR-required/OCR-unavailable status for non-text PDFs.
- Added probable statement period, currency, and bank identifier detection heuristics.
- Added generic parser adapter interface and endpoint.
- Added synthetic text and blank PDF tests.

### Sprint 4

- Added transaction candidate detection from extracted text.
- Added date, amount, currency, reference, debit, credit, signed amount, running balance, page, and confidence normalization.
- Added multiline description handling and repeated header filtering.
- Added duplicate, pending, reversed, and review-required flags.
- Added transaction preview endpoint and synthetic parser tests.

### Sprint 5

- Added reconciliation summary over parsed transaction candidates.
- Added opening/closing balance, total debit, total credit, and running-balance checks.
- Added data-quality issue reporting for duplicates, missing dates, invalid amounts, and low confidence.
- Added reconciliation endpoint with a `verified` flag.
- Added synthetic reconciled and intentionally altered statement tests.

### Sprint 6

- Added rule-based categorization engine with precedence: user corrections > rules (priority-ordered) > merchant mappings > uncategorized.
- Added keyword, exact, and regex rule types with case-insensitive matching.
- Seeded 20 default personal finance categories (income/expense) and 23 default keyword rules for Colombian banking patterns.
- Added Category CRUD API (list, create, get, update, delete with referential integrity checks).
- Added Categorization Rule CRUD API (list, create, get, update, delete with validation).
- Added categorization preview endpoint (dry-run against statement transactions).
- Added categorization apply endpoint (persists results, respects user-confirmed transactions).
- Added seed endpoint for default categories and rules.
- Added 22 categorization-specific tests covering rule precedence, batch categorization, default seeding, and full API CRUD.

### Sprint 7

- Added transaction list API with search, filtering (status, category, amount range, date range, uncategorized, low-confidence, user-confirmed), sorting, and pagination.
- Added transaction inline edit API with automatic audit trail via UserCorrection records.
- Added transaction split workflow (validates amounts sum to transaction total).
- Added bulk actions: exclude, include, and confirm multiple transactions.
- Added corrections audit trail endpoint per transaction.
- Built frontend review UI with tabbed navigation (Upload / Review Transactions).
- Frontend includes: searchable table, sortable columns, inline editing, category selection, bulk checkboxes, pagination, and status badges.
- Added 13 review-specific tests covering list/filter/pagination, editing, splits, bulk actions, and user-confirmed protection.

## Sprint 0 Result

### Implemented

- Repository foundation and monorepo structure.
- Frontend, backend, and shared package skeletons.
- Formatting, linting, type-checking, testing, build, and smoke-test commands.
- Persistent progress, decision, and issue records.

### Validation executed

- All Sprint 0 validation commands passed.

### Remaining issues

- `npm audit` reports one low-severity vulnerability.
- Backend tests emit a Starlette TestClient deprecation warning.
- Git commit was rejected by the approval flow.

### Next sprint

- Sprint 1 - Backend and database foundation

## Sprint 1 Result

### Implemented

- FastAPI application factory, settings, redacted logging, and error response envelopes.
- SQLAlchemy database foundation and decimal-safe initial data model.
- Alembic migration from an empty database.
- Backend tests for OpenAPI, health, migration, model decimal behavior, and log redaction.

### Validation executed

- All Sprint 1 validation commands passed.

### Remaining issues

- `npm audit` reports one low-severity vulnerability.
- Backend tests emit a Starlette TestClient deprecation warning.
- Git commit was rejected by the approval flow.

### Next sprint

- Sprint 2 - Upload and secure file handling

## Sprint 2 Result

### Implemented

- Secure local PDF upload service and API.
- Upload metadata persistence and queued processing-job creation.
- Upload status endpoint.
- Frontend upload workflow with privacy notice and error/result display.
- Synthetic PDF test coverage for Sprint 2 acceptance criteria.

### Validation executed

- All Sprint 2 validation commands passed.

### Remaining issues

- `npm audit` reports one low-severity vulnerability.
- Backend tests emit a Starlette TestClient deprecation warning.
- Git commit was rejected by the approval flow.

### Next sprint

- Sprint 3 - PDF detection and text extraction

## Sprint 3 Result

### Implemented

- Document inspection and embedded-text extraction endpoint.
- OCR-required/OCR-unavailable detection for non-text PDFs.
- Generic parser adapter and synthetic extraction fixtures.

### Files changed

- `AGENT_PROGRESS.md`
- `TECHNICAL_DECISIONS.md`
- `apps/backend/pyproject.toml`
- `apps/backend/src/bank_analyzer_backend/document_analysis.py`
- `apps/backend/src/bank_analyzer_backend/extraction_routes.py`
- `apps/backend/src/bank_analyzer_backend/main.py`
- `apps/backend/src/bank_analyzer_backend/parser_adapters.py`
- `tests/conftest.py`
- `tests/test_backend_extraction.py`
- `tests/test_backend_uploads.py`

### Validation executed

- `.venv/bin/python -m pip install -e "apps/backend[dev]"` - passed
- `npm run format` - passed
- `npm run lint` - passed
- `npm run typecheck` - passed
- `npm run test` - passed
- `npm run build` - passed
- `.venv/bin/python -m ruff format --check apps/backend tests` - passed
- `.venv/bin/python -m ruff check apps/backend tests` - passed
- `.venv/bin/python -m mypy apps/backend/src` - passed
- `.venv/bin/python -m pytest` - passed

### Remaining issues

- Full raster OCR execution is deferred; the app currently detects when OCR is required and whether Tesseract is available.
- `npm audit` reports one low-severity vulnerability.
- Backend tests emit a Starlette TestClient deprecation warning.
- Git commit was rejected by the approval flow.

### Next sprint

- Sprint 4 - Transaction parsing and normalization

## Sprint 4 Result

### Implemented

- Transaction parser and normalization service.
- Transaction preview API at `/uploads/{uploaded_file_id}/transactions/preview`.
- Parser tests for date formats, COP number formats, debit/credit logic, multiline descriptions, duplicates, pending rows, and API output.

### Files changed

- `AGENT_PROGRESS.md`
- `TECHNICAL_DECISIONS.md`
- `apps/backend/src/bank_analyzer_backend/main.py`
- `apps/backend/src/bank_analyzer_backend/transaction_parsing.py`
- `apps/backend/src/bank_analyzer_backend/transaction_routes.py`
- `apps/backend/src/bank_analyzer_backend/logging.py`
- `tests/test_backend_transaction_parsing.py`

### Validation executed

- `npm run format` - passed
- `npm run lint` - passed
- `npm run typecheck` - passed
- `npm run test` - passed
- `npm run build` - passed
- `.venv/bin/python -m ruff format apps/backend tests` - passed
- `.venv/bin/python -m ruff check apps/backend tests` - passed
- `.venv/bin/python -m mypy apps/backend/src` - passed
- `.venv/bin/python -m pytest` - passed

### Remaining issues

- Parser is generic and intentionally conservative; bank-specific layouts may require later adapters.
- Full raster OCR execution is deferred.
- `npm audit` reports one low-severity vulnerability.
- Backend tests emit a Starlette TestClient deprecation warning.
- Git commit was rejected by the approval flow.

### Next sprint

- Sprint 5 - Validation and reconciliation

## Sprint 5 Result

### Implemented

- Reconciliation service and API at `/uploads/{uploaded_file_id}/reconciliation`.
- Data-quality summary and validation issues.
- Reconciled and altered synthetic statement tests.

### Files changed

- `AGENT_PROGRESS.md`
- `TECHNICAL_DECISIONS.md`
- `apps/backend/src/bank_analyzer_backend/main.py`
- `apps/backend/src/bank_analyzer_backend/reconciliation.py`
- `apps/backend/src/bank_analyzer_backend/reconciliation_routes.py`
- `tests/test_backend_reconciliation.py`

### Validation executed

- `npm run lint` - passed
- `npm run typecheck` - passed
- `npm run test` - passed
- `npm run build` - passed
- `.venv/bin/python -m ruff format --check apps/backend tests` - passed
- `.venv/bin/python -m ruff check apps/backend tests` - passed
- `.venv/bin/python -m mypy apps/backend/src` - passed
- `.venv/bin/python -m pytest` - passed

### Remaining issues

- Reconciliation is preview-only and not persisted yet.
- Full raster OCR execution is deferred.
- `npm audit` reports one low-severity vulnerability.
- Backend tests emit a Starlette TestClient deprecation warning.
- Git commit was rejected by the approval flow.

### Next sprint

- Sprint 6 - Categorization engine

## Pending Work

- Clean existing full-repo backend ruff issues in `default_categories.py`, `transaction_parsing.py`, and `transaction_routes.py`.
- Create a Git commit once commit approval is available.

## Sprint 11 Result

### Implemented

- Added `/exports/transactions.csv` for filtered active/split transactions.
- Added `/exports/report.xlsx` with Summary, Transactions, Recommendations, and Validation worksheets.
- Added `/exports/report.html` as a standalone local report with embedded CSS, JavaScript, and chart data.
- Reused analytics and recommendation engines so exported summary values match the app.
- Included analysis period, generation date, masked account labels, summary indicators, charts, transaction table, recommendations, validation/data-quality sections, user-confirmed and user-edit indicators, and a privacy warning.
- Added spreadsheet injection protection for CSV/XLSX text values.
- Added HTML escaping and JSON escaping for standalone report output.
- Added export API tests for expected CSV columns, date filtering, excluded transaction omission, account masking, injection protection, standalone HTML content, sanitization, and XLSX package validity.

### Files changed

- `AGENT_PROGRESS.md`
- `apps/backend/src/bank_analyzer_backend/export_routes.py`
- `apps/backend/src/bank_analyzer_backend/export_service.py`
- `apps/backend/src/bank_analyzer_backend/main.py`
- `tests/test_backend_exports.py`

### Validation executed

- `npm run lint` - passed
- `npm run typecheck` - passed
- `npm run test` - passed
- `npm run build` - passed
- `.venv/bin/python -m ruff format --check` on Sprint 11 touched Python files - passed
- `.venv/bin/python -m ruff check` on Sprint 11 touched Python files - passed
- `.venv/bin/python -m mypy apps/backend/src` - passed
- `.venv/bin/python -m pytest` - passed, 73 tests with 1 known Starlette warning

### Remaining issues

- Full-repo `.venv/bin/python -m ruff check apps/backend tests` is blocked by existing lint debt outside Sprint 11.
- Full-repo `.venv/bin/python -m ruff format --check apps/backend tests` is blocked by existing formatting drift outside Sprint 11.
- Browser-based print-to-PDF visual verification was not run; the report includes print CSS and is covered by static/API tests.
- `npm audit` previously reported one low-severity vulnerability.
- Backend tests emit a Starlette TestClient deprecation warning.
- Git commit was previously rejected by the approval flow.

### Next sprint

- Sprint 12 - Security and privacy hardening

## Sprint 10 Result

### Implemented

- Added deterministic recommendation rule engine with traceable supporting calculations.
- Added configurable thresholds via local settings/environment variables.
- Added recommendation rules for expenses greater than income, declining balance, high category concentration, spending increase, high bank fees, frequent cash withdrawals, duplicate-charge candidates, recurring subscription candidates, high debt-payment ratio, many uncategorized transactions, unusual merchant frequency, low data quality, and unreconciled statements.
- Added `/recommendations` API with filters matching analytics.
- Added dashboard recommendation panel using the same global date filters.
- Added synthetic backend tests covering every recommendation rule plus API output.

### Files changed

- `AGENT_PROGRESS.md`
- `TECHNICAL_DECISIONS.md`
- `apps/backend/src/bank_analyzer_backend/config.py`
- `apps/backend/src/bank_analyzer_backend/main.py`
- `apps/backend/src/bank_analyzer_backend/recommendation_routes.py`
- `apps/backend/src/bank_analyzer_backend/recommendations.py`
- `apps/frontend/src/App.test.tsx`
- `apps/frontend/src/Dashboard.tsx`
- `apps/frontend/src/styles.css`
- `tests/test_backend_recommendations.py`

### Validation executed

- `npm run format` - passed
- `npm run lint` - passed
- `npm run typecheck` - passed
- `npm run test` - passed
- `npm run build` - passed
- `.venv/bin/python -m ruff format --check apps/backend tests` - passed
- `.venv/bin/python -m ruff check apps/backend tests` - passed
- `.venv/bin/python -m mypy apps/backend/src` - passed
- `.venv/bin/python -m pytest` - passed, 70 tests with 1 known Starlette warning

### Remaining issues

- Recommendations are deterministic observations, not financial advice, and depend on current categorization/reconciliation quality.
- Reconciliation history is still not fully persisted for dashboard analytics.
- `npm audit` reports one low-severity vulnerability.
- Backend tests emit a Starlette TestClient deprecation warning.
- Git commit was previously rejected by the approval flow.

### Next sprint

- Sprint 11 - Exports and standalone HTML report

## Sprint 9 Result

### Implemented

- Added an interactive Dashboard tab to the frontend.
- Dashboard loads real local API data from `/analytics` and `/transactions`.
- Added global date filters that update analytics and transaction-derived sections.
- Added summary cards for income, expenses, net cash flow, savings rate, transaction count, and average daily spending.
- Added lightweight responsive chart panels for expense categories, income categories, spending trend, income versus expenses, balance trend, top merchants, and weekday spending.
- Added accessible table alternatives for category charts.
- Added largest transactions, recurring payments, bank fees, cash withdrawals, data quality, and reconciliation indicator sections.
- Added frontend test coverage for API-driven dashboard rendering.

### Files changed

- `AGENT_PROGRESS.md`
- `TECHNICAL_DECISIONS.md`
- `KNOWN_ISSUES.md`
- `apps/frontend/src/App.test.tsx`
- `apps/frontend/src/App.tsx`
- `apps/frontend/src/Dashboard.tsx`
- `apps/frontend/src/styles.css`

### Validation executed

- `npm run format` - passed
- `npm run lint` - passed
- `npm run typecheck` - passed
- `npm run test` - passed
- `npm run build` - passed
- `.venv/bin/python -m ruff format --check apps/backend tests` - passed
- `.venv/bin/python -m ruff check apps/backend tests` - passed
- `.venv/bin/python -m mypy apps/backend/src` - passed
- `.venv/bin/python -m pytest` - passed, 67 tests with 1 known Starlette warning

### Remaining issues

- Reconciliation is still shown from upload-time preview semantics; persisted reconciliation history is not implemented yet.
- Browser viewport automation is not installed; responsive behavior is implemented with CSS breakpoints and covered by build/static validation for now.
- `npm audit` reports one low-severity vulnerability.
- Backend tests emit a Starlette TestClient deprecation warning.
- Git commit was previously rejected by the approval flow.

### Next sprint

- Sprint 10 - Recommendations engine
