# Bank Statement Analyzer Project Specification

## Project Context

This is a personal project for local use. It is not a commercial banking product, a hosted SaaS application, or a regulated production system.

The goal is to build a useful local tool for analyzing bank statement PDFs with enough reliability to avoid misleading financial conclusions. The implementation should be pragmatic and incremental. It does not need enterprise-grade polish, perfect coverage, production deployment hardening, or exhaustive support for every bank format at this stage.

## Operating Model

- The application runs locally on the user's machine.
- Statement processing is local by default.
- No telemetry, analytics, external AI calls, or remote document processing should be enabled by default.
- Tests and examples must use synthetic statements only.
- Do not invent financial data, balances, transactions, or PDF extraction results.
- Real statements and extracted real financial data must not be committed.

## Engineering Standard

Favor a working, maintainable implementation over perfection.

Required:

- Keep user financial data private by default.
- Avoid logging statement contents, account numbers, or sensitive identifiers.
- Use decimal-safe money handling.
- Surface uncertainty instead of pretending extracted data is verified.
- Keep commands documented and runnable locally.
- Add focused tests for behavior that could corrupt data, misclassify uploads, or produce wrong totals.

Not required for the current personal/local phase:

- Enterprise authentication or multi-user account management.
- Production-grade deployment infrastructure.
- Comprehensive CI/CD.
- Exhaustive accessibility audits.
- Perfect visual design.
- Full support for every bank statement layout.
- High-scale background processing.
- Sophisticated observability, telemetry, or alerting.
- Expensive refactors when a simple local solution is enough.

## Product Goal

The application should let the user:

1. Upload one or more local bank statement PDFs.
2. Validate that uploaded files are PDFs and safe enough to process locally.
3. Extract statement text where possible.
4. Parse transactions into a reviewable table.
5. Reconcile extracted totals where statement data permits.
6. Categorize transactions with transparent local rules.
7. Let the user correct uncertain or wrong data.
8. Show practical local financial summaries and charts.
9. Export useful data and a standalone local report when feasible.

## Implementation Priorities

1. Correctness for financial amounts, dates, and reconciliation.
2. Privacy and local-only processing.
3. Simple user workflow.
4. Maintainable code.
5. Focused tests for risky behavior.
6. Nice-to-have polish only after the core workflow works.

## Scope Guidance for Sprints

Use `IMPLEMENTATION_SPRINTS.md` as the implementation order, but interpret each sprint pragmatically:

- Implement the smallest useful version that satisfies the personal/local project goal.
- Prefer clear recoverable errors over complex fallback systems.
- Optional integrations can be documented as deferred instead of implemented.
- OCR is useful but should be optional if system dependencies are unavailable.
- Docker, CI, deployment, and hardening work should be lightweight unless needed for local reproducibility.
- It is acceptable to record limitations in `KNOWN_ISSUES.md` rather than overbuilding.

## Privacy Rules

- Store uploaded files under secure internal filenames.
- Keep original filenames as metadata only.
- Avoid printing or logging PDF contents.
- Mask account identifiers in UI and exports.
- Use synthetic fixtures for tests.
- Delete temporary files after validation or failure.

## Acceptance Philosophy

A sprint is complete when the implemented behavior works locally, important failure modes are covered, and known limitations are honestly documented. Perfect coverage, perfect UI, or production-grade infrastructure are not required unless explicitly requested later.
