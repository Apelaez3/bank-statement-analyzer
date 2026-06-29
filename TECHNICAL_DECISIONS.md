# Technical Decisions

## ADR-001: Monorepo with React frontend and Python backend

- Status: Accepted
- Date: 2026-06-23
- Context: Sprint 0 requires a maintainable monorepo, frontend skeleton, backend skeleton, strict TypeScript, and Python backend quality tooling.
- Decision: Use npm workspaces for `apps/frontend` and `packages/shared`, Vite with React for the frontend, and a FastAPI-compatible Python package in `apps/backend`.
- Alternatives considered: Single application repository, Next.js full-stack app, Python-rendered templates.
- Consequences: Frontend and backend can evolve independently while sharing typed contracts through `packages/shared`. The project needs both npm and Python dependency installation.

## ADR-002: Local-first privacy default

- Status: Accepted
- Date: 2026-06-23
- Context: The sprint instructions require privacy by default and forbid invented financial data or PDF extraction results.
- Decision: Keep all initial processing local, avoid telemetry, and allow only synthetic sample data in the repository.
- Alternatives considered: Hosted analytics or external AI processing by default.
- Consequences: Future AI features must be optional, explicit, and recorded with provenance and user consent.

## ADR-003: Backend reload is opt-in

- Status: Accepted
- Date: 2026-06-23
- Context: The backend smoke test must start reliably in local and sandboxed environments. Uvicorn reload mode creates filesystem watchers that can fail under restricted permissions.
- Decision: Default `BANK_ANALYZER_RELOAD` to `false` and require explicit opt-in for reload behavior.
- Alternatives considered: Enable reload automatically in development based on `BANK_ANALYZER_ENV`.
- Consequences: Local startup is more predictable. Developers who want reload can set `BANK_ANALYZER_RELOAD=true`.

## ADR-004: Decimal-safe monetary storage

- Status: Accepted
- Date: 2026-06-23
- Context: Financial calculations must not use binary floating-point storage.
- Decision: Store monetary database fields with SQLAlchemy `Numeric(18, 2, asdecimal=True)` and represent values as Python `Decimal`.
- Alternatives considered: Integer minor units, floating point columns, text columns.
- Consequences: SQLite development and PostgreSQL production remain compatible for fixed-scale monetary values. Future multi-currency precision changes may require per-currency scale handling.

## ADR-005: Alembic for schema migrations

- Status: Accepted
- Date: 2026-06-23
- Context: Sprint 1 requires migrations from an empty database and PostgreSQL compatibility.
- Decision: Use Alembic migrations under `apps/backend/migrations` with SQLAlchemy metadata as the model source.
- Alternatives considered: Direct `Base.metadata.create_all`, hand-written SQL scripts only.
- Consequences: Schema changes are versioned and testable. Developers must run `alembic upgrade head` when database models change.

## ADR-006: Local structural PDF validation for uploads

- Status: Accepted
- Date: 2026-06-23
- Context: Sprint 2 requires rejecting invalid, corrupted, duplicate, empty, oversized, and password-protected PDFs without logging or inventing statement contents.
- Decision: Use `pypdf` for structural PDF inspection during upload, SHA-256 for duplicate detection, temporary files for bounded writes, and UUID-based internal filenames.
- Alternatives considered: Trusting MIME type only, parsing statement text during upload, storing original filenames directly.
- Consequences: Upload validation stays local and privacy-preserving. Text extraction remains deferred to Sprint 3.

## ADR-007: Pragmatic text extraction before OCR

- Status: Accepted
- Date: 2026-06-23
- Context: Sprint 3 requires PDF detection and text extraction, while the project scope now prioritizes a useful personal local tool over full OCR infrastructure.
- Decision: Use `pypdf` embedded-text extraction first, record extraction method and confidence per page, detect OCR-required pages, and report whether `tesseract` is installed.
- Alternatives considered: Add full OCR rasterization immediately, require Tesseract as a mandatory dependency, or defer all scanned PDFs.
- Consequences: Text-based PDFs work locally now. Scanned/image-only PDFs get a clear recoverable OCR-required status, and full OCR execution can be added later without changing upload semantics.

## ADR-008: Transaction preview before persistence

- Status: Accepted
- Date: 2026-06-23
- Context: Sprint 4 needs transaction parsing and normalization, but the local personal workflow benefits from review before committing extracted financial data.
- Decision: Add a transaction preview endpoint that parses extracted text into normalized candidates, preserves raw lines, and flags duplicates, pending rows, and low-confidence rows without persisting final transaction records yet.
- Alternatives considered: Persist all parsed candidates immediately, or wait until review UI exists.
- Consequences: Parsing behavior can be tested and inspected now while later review/correction work can decide which candidates become saved transactions.

## ADR-009: Reconciliation preview before verified analytics

- Status: Accepted
- Date: 2026-06-23
- Context: Sprint 5 requires validation and reconciliation, and the UI must not describe unreconciled data as verified.
- Decision: Add a reconciliation preview endpoint that calculates totals from parsed candidates, compares optional statement totals and balances, and returns explicit issues plus a `verified` flag.
- Alternatives considered: Persist validation results immediately, block all analytics until every statement is perfect, or skip validation until dashboard work.
- Consequences: The app can warn about unreliable data early while remaining lightweight for local use. Persistence of validation results can be added after review workflows mature.

## ADR-010: Lightweight dashboard charts without a charting dependency

- Status: Accepted
- Date: 2026-06-23
- Context: Sprint 9 requires charts and mobile-friendly dashboard views, while the project is a personal local tool and should avoid unnecessary dependencies.
- Decision: Build dashboard visuals with semantic React markup, CSS bars, and table alternatives instead of adding a charting package.
- Alternatives considered: Add Recharts, Chart.js, or a canvas/SVG charting wrapper.
- Consequences: The dashboard remains simple, local, and easy to maintain. More sophisticated charts can be added later if the personal workflow needs them.

## ADR-011: Deterministic recommendation rules

- Status: Accepted
- Date: 2026-06-23
- Context: Sprint 10 requires transparent financial observations without inventing user goals or making advice-like claims.
- Decision: Generate recommendations with deterministic local rules over persisted transactions, analytics summaries, and validation results. Every recommendation includes a rule ID, supporting calculation, source period, values, action, and disclaimer category.
- Alternatives considered: LLM-generated recommendations, hardcoded sample recommendations, or frontend-only heuristics.
- Consequences: Recommendations are explainable, testable, and private by default. They are limited by current categorization and reconciliation quality.
