# Run the Bank Statement Analyzer Locally

This guide explains how to run the Bank Statement Analyzer on your local machine for development.

The app has two processes:

- **Backend**: FastAPI app in `apps/backend`
- **Frontend**: React/Vite app in `apps/frontend`

The backend parses PDFs locally. AI providers only receive structured transaction data.

## Prerequisites

- Node.js `22+`
- npm `10+`
- Python `3.12+`
- Git
- Optional: [Ollama](https://ollama.com) for local AI

## 1. Install Dependencies

From the repository root:

```bash
npm install
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e "apps/backend[dev]"
```

## 2. Create `.env`

Create a `.env` file in the repository root.

For local Ollama:

```env
BANK_ANALYZER_ENV=development
BANK_ANALYZER_LOG_LEVEL=INFO
BANK_ANALYZER_RELOAD=false
BANK_ANALYZER_DATABASE_URL=sqlite:///./data/bank_analyzer.db
BANK_ANALYZER_UPLOAD_DIR=./uploads
BANK_ANALYZER_MAX_UPLOAD_BYTES=10485760
BANK_ANALYZER_AI_ENABLED=true
BANK_ANALYZER_AI_PROVIDER=ollama
BANK_ANALYZER_OLLAMA_BASE_URL=http://localhost:11434
BANK_ANALYZER_OLLAMA_MODEL=qwen2.5:7b
BANK_ANALYZER_AI_PROMPT_VERSION=ai-mvp-v1

VITE_API_BASE_URL=http://localhost:8000
```

If port `8000` is already in use, run the backend on `8001` and set:

```env
VITE_API_BASE_URL=http://localhost:8001
```

## 3. Optional: Start Ollama

Install Ollama using the recommended method for your OS.

On macOS with Homebrew:

```bash
brew install ollama
brew services start ollama
ollama pull qwen2.5:7b
```

Verify Ollama:

```bash
curl http://localhost:11434/api/tags
```

## 4. Start the Backend

Activate the virtual environment first:

```bash
. .venv/bin/activate
mkdir -p data
python -m alembic -c apps/backend/alembic.ini upgrade head
python -m bank_analyzer_backend
```

The backend defaults to:

```text
http://localhost:8000
```

To run on port `8001`:

```bash
BANK_ANALYZER_PORT=8001 python -m bank_analyzer_backend
```

Verify the backend:

```bash
curl http://localhost:8000/health
```

or, if using port `8001`:

```bash
curl http://localhost:8001/health
```

## 5. Start the Frontend

In a second terminal:

```bash
npm run dev:frontend
```

The frontend usually runs at:

```text
http://localhost:5173
```

Upload PDFs from the **Upload** tab. The backend processes each saved file in
the background, even if you leave the tab. **Upload history** shows each
document's progress, saved details, and any error. Use **Retry** for a failed
import to reuse the saved PDF. Keep the backend running while imports finish.

If you want to force a specific frontend port:

```bash
VITE_API_BASE_URL=http://localhost:8001 npm --workspace apps/frontend run dev -- --host 127.0.0.1 --port 5174
```

Then open:

```text
http://127.0.0.1:5174
```

## 6. Quick Smoke Test

With backend and frontend running:

```bash
curl http://localhost:8000/health
curl "http://localhost:8000/categories?kind=expense"
curl "http://localhost:8000/transactions?page=1&page_size=10"
```

If you are using port `8001`, replace `8000` with `8001`.

For Ollama AI:

```bash
curl http://localhost:8000/ai/chat \
  -H "Content-Type: application/json" \
  -d '{"question":"What data is available?"}'
```

## Useful Commands

Frontend:

```bash
npm run lint
npm run typecheck
npm run test
npm run build
```

Backend:

```bash
. .venv/bin/activate
python -m ruff format apps/backend tests
python -m ruff check apps/backend tests
python -m mypy apps/backend/src
python -m pytest
```

## Troubleshooting

### Frontend is not loading data

Check that `VITE_API_BASE_URL` points to the backend port you are actually using.

Example:

```env
VITE_API_BASE_URL=http://localhost:8001
```

Restart the frontend after changing `.env`.

### Backend port is already in use

Run the backend on another port:

```bash
BANK_ANALYZER_PORT=8001 python -m bank_analyzer_backend
```

Then update:

```env
VITE_API_BASE_URL=http://localhost:8001
```

### Ollama is not responding

Check the service:

```bash
ollama list
curl http://localhost:11434/api/tags
```

Pull the configured model if it is missing:

```bash
ollama pull qwen2.5:7b
```

### Manual expenses return `404`

Make sure the backend process was restarted after code changes:

```bash
python -m bank_analyzer_backend
```

Then verify:

```bash
curl http://localhost:8000/expenses \
  -H "Content-Type: application/json" \
  -d '{"date":"2026-06-28","amount":50000,"description":"Lunch"}'
```

## Privacy Notes

- Do not commit real bank statements.
- Do not commit real extracted transaction data.
- Do not commit secrets or API keys.
- Keep `.env` local.
- Use synthetic sample data for tests and examples.
