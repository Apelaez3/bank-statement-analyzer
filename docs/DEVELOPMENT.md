# Development

## Sprint Workflow

This project is implemented one sprint at a time according to `IMPLEMENTATION_SPRINTS.md`.

## Local Commands

Frontend and shared package:

```bash
npm install
npm run lint
npm run typecheck
npm run test
npm run build
```

Backend:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e "apps/backend[dev]"
cd apps/backend
alembic upgrade head
cd ../..
python -m ruff format apps/backend tests
python -m ruff check apps/backend tests
python -m mypy apps/backend/src
python -m pytest
python -m bank_analyzer_backend
```

## Data Rules

- Keep real bank statements out of the repository.
- Use `sample-data` for synthetic fixtures only.
- Do not paste real PDF extraction results into tests or documentation.
