# Known Issues

## Open

### ISSUE-002: npm audit reports one low-severity vulnerability

- Severity: Low
- Sprint discovered: Sprint 0
- Description: `npm install` completed with one low-severity vulnerability reported by npm audit.
- Reproduction: Run `npm audit`.
- Impact: No current Sprint 0 acceptance criteria are blocked, but the dependency tree should be reviewed before release.
- Workaround: None required for local Sprint 0 development.
- Proposed fix: Review `npm audit` details and update the affected package when compatible with the project.

### ISSUE-003: FastAPI TestClient emits Starlette deprecation warning

- Severity: Low
- Sprint discovered: Sprint 0
- Description: `python -m pytest` passes but emits a warning that Starlette's current `TestClient` path using `httpx` is deprecated.
- Reproduction: Run `.venv/bin/python -m pytest`.
- Impact: Tests pass today, but future Starlette/httpx compatibility should be monitored.
- Workaround: Continue using the current test client until Sprint 1 API test structure is expanded.
- Proposed fix: Revisit once the backend dependency versions settle; install or migrate to the recommended client if needed.

### ISSUE-004: Git commit was rejected by approval flow

- Severity: Low
- Sprint discovered: Sprint 0
- Description: Git was initialized and files were staged, but `git commit -m "chore: establish repository foundation"` was rejected by the approval flow.
- Reproduction: Attempt the same commit command in the current repository.
- Impact: Sprint checkpoint commits are not available yet, although implementation files remain in the working tree.
- Workaround: Continue implementation and validation without claiming commits were made.
- Proposed fix: Run the desired commit manually or approve a future `git commit` request.

### ISSUE-005: Full raster OCR execution is deferred

- Severity: Medium
- Sprint discovered: Sprint 3
- Description: The app detects PDFs that likely require OCR and reports whether Tesseract is available, but it does not yet rasterize pages and run OCR.
- Reproduction: Upload a scanned/image-only PDF and call `/uploads/{uploaded_file_id}/inspection`.
- Impact: Text-based PDFs can be extracted, but scanned PDFs require later OCR implementation before transaction parsing can use their contents.
- Workaround: Use text/selectable PDFs for the current local workflow.
- Proposed fix: Add optional page rasterization plus Tesseract execution when the local system dependency is available.

### ISSUE-006: Dashboard responsive behavior has no browser automation coverage yet

- Severity: Low
- Sprint discovered: Sprint 9
- Description: The dashboard has responsive CSS breakpoints and passes frontend build/test validation, but no Playwright or browser viewport automation is installed in the project yet.
- Reproduction: Run the current test suite; it uses jsdom and does not measure desktop/mobile layout.
- Impact: Layout regressions could be missed until manual browser review.
- Workaround: Run the app locally and resize the browser when checking dashboard changes.
- Proposed fix: Add lightweight browser smoke tests in Sprint 13 if the local workflow needs stronger UI regression coverage.

### ISSUE-007: Reconciliation history is not persisted for dashboard analytics

- Severity: Low
- Sprint discovered: Sprint 9
- Description: The dashboard shows a reconciliation indicator, but full reconciliation detail still comes from upload-time preview endpoints rather than persisted validation history.
- Reproduction: Open the Dashboard tab after importing transactions; reconciliation status is summarized instead of linked to a saved validation result.
- Impact: Users need to check the Upload processing result for detailed reconciliation issues.
- Workaround: Review reconciliation immediately after upload and use the dashboard as a financial summary, not as proof that the statement is verified.
- Proposed fix: Persist validation results per statement and expose them through a dashboard-friendly API.

## Resolved

### ISSUE-001: `PROJECT_SPEC.md` is empty

- Severity: High
- Sprint discovered: Sprint 0
- Date resolved: 2026-06-23
- Resolution: Populated `PROJECT_SPEC.md` with personal/local-first project scope and pragmatic acceptance guidance.
