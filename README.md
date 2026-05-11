# Codebase Investigator

FastAPI + single-file HTML/JS app that investigates a public GitHub repository, answers questions with file/line citations, and returns a separate audit for trustworthiness.

## What this MVP does

- Public GitHub URL ingestion through GitHub Contents API.
- Plain-English codebase Q&A grounded with citations in format `[path:start-end]`.
- Separate audit pass (separate LLM prompt/context) plus programmatic citation checks.
- Multi-turn memory with simple prior-claims summary to reduce drift and surface contradictions.
- One static frontend file (`app/static/index.html`) served by FastAPI (no npm, no Vite).

## Stack

- Python 3.11+
- FastAPI
- Poetry
- Vanilla HTML/CSS/JS
- LLM provider: xAI Grok

## Setup (Poetry)

1. Install Poetry:
   - [https://python-poetry.org/docs/#installation](https://python-poetry.org/docs/#installation)
2. Install dependencies:
   - `poetry install`
3. Copy env template:
   - `cp .env.example .env`
4. Add your xAI API key in `.env`:
   - `XAI_API_KEY=...`
5. Run app:
   - `poetry run uvicorn app.main:app --host 0.0.0.0 --port 8000`
6. Open:
   - `http://localhost:8000`

## Environment variables

See `.env.example` for full list.

Required for LLM calls:
- `XAI_API_KEY`

Optional:
- `GITHUB_TOKEN` (higher GitHub API rate limits)
- `XAI_MODEL` (default: `grok-4.3`)
- `MOCK_LLM_MODE` (`true`/`false`, default: `false`)

### Running without xAI credits

If you want to demo the full flow without paid model credits:

- Set `MOCK_LLM_MODE=true` in `.env`
- Start the app normally

In this mode, answer and audit are deterministic mock outputs so reviewers can still validate request flow, citations, memory, and response contract.
Mock citations intentionally prefer `README.md` when present to keep demo outputs easy to interpret.

## API

### `POST /api/chat`

Request:

```json
{
  "repo_url": "https://github.com/owner/repo",
  "question": "How does auth work here?",
  "session_id": "optional-session-id"
}
```

All `/api/*` endpoints use a consistent envelope:

```json
{
  "success": true,
  "statusCode": 200,
  "message": "Success.",
  "data": {},
  "error": null
}
```

For errors:

```json
{
  "success": false,
  "statusCode": 400,
  "message": "Request failed.",
  "data": null,
  "error": {
    "code": "http_error",
    "message": "Human-readable error message"
  }
}
```

`/api/chat` success `data` includes:
- `answer`
- `citations`
- `audit` (trust level, warnings, contradiction flags, citation check results)
- `session_id`

### `GET /api/health`
Simple healthcheck.

### `GET /api/bootstrap`
Shows config status (key presence booleans, provider selection).

## OpenAPI docs

FastAPI auto-generates API documentation:

- `/docs` for Swagger UI
- `/redoc` for ReDoc
- `/openapi.json` for the raw OpenAPI schema

## Deployment

### Railway
- `railway.json` is included.
- `nixpacks.toml` is included to force Poetry-based install on deploy.
- Start command uses: `poetry run uvicorn app.main:app --host 0.0.0.0 --port $PORT`

### Render
- `render.yaml` is included.
- `runtime.txt` pins Python 3.11 for reproducible deploy behavior.

## Scope limits (intentional day-one cuts)

- Text/line-based grounding only (no AST analysis yet).
- In-memory index and memory only (no persistent database).
- Public GitHub repos only.
- No required streaming (regular POST response baseline).

## Notes on audit requirement

The audit is not self-confidence from the same answer call:
- Answer generation and audit are separate model invocations with distinct prompts/contexts.
- Programmatic citation validation runs independently to catch missing/invalid citations.