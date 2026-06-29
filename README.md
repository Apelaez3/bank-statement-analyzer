# Bank Statement Analyzer

Local-first application for analyzing synthetic or user-provided bank statement PDFs. The implementation follows `IMPLEMENTATION_SPRINTS.md`; `PROJECT_SPEC.md` is currently empty and tracked as a known issue.

## Repository Layout

- `apps/frontend` - React frontend.
- `apps/backend` - Python backend.
- `packages/shared` - Shared TypeScript types.
- `tests` - Cross-application tests.
- `docs` - Project documentation.
- `sample-data` - Synthetic fixtures only.

## Development Commands

For a complete local setup walkthrough, see [Run Locally](docs/RUN_LOCALLY.md).

Install dependencies:

```bash
npm install
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e "apps/backend[dev]"
```

Run checks:

```bash
npm run format
npm run lint
npm run typecheck
npm run test
npm run build
python -m ruff format apps/backend tests
python -m ruff check apps/backend tests
python -m mypy apps/backend/src
python -m pytest
```

Run database migrations:

```bash
cd apps/backend
alembic upgrade head
```

Start applications:

```bash
npm run dev:frontend
python -m bank_analyzer_backend
```

The backend listens on `http://localhost:8000` by default. The frontend reads `VITE_API_BASE_URL`.

## Privacy

Use synthetic data in tests and examples. Do not commit real bank statements, extracted real transaction data, account numbers, or secrets.
