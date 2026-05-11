# How This Repo Works

## What this project does

`codebase-investigator` is a FastAPI app with a single static HTML frontend.

It lets a user:

1. Paste a public GitHub repository URL.
2. Ask a natural-language question about that codebase.
3. Receive:
   - an answer grounded in file/line citations, and
   - an independent audit of answer trustworthiness.

The app is designed as a lightweight MVP:

- no frontend build step
- no npm/Vite
- in-memory state
- line-based grounding (not AST-level)

---

## High-level architecture

### Frontend

- `app/static/index.html`
  - Plain HTML + vanilla JS
  - Sends requests to `POST /api/chat`
  - Renders answer and audit side-by-side

- `app/static/styles.css`
  - UI styling

### Backend API

- `app/main.py`
  - App bootstrap only
  - Mounts static files
  - Includes routers
  - Registers global exception handlers

- `app/controllers/api_controller.py`
  - API endpoints:
    - `GET /api/health`
    - `GET /api/bootstrap`
    - `POST /api/chat`
  - Orchestrates indexing, retrieval, answer generation, audit, and memory updates

- `app/controllers/site_controller.py`
  - Site endpoints:
    - `GET /`
    - `GET /favicon.ico`

### Services

- `app/services/github_fetcher.py`
  - Parses GitHub URL
  - Calls GitHub Contents API
  - Applies scope filters/limits
  - Produces text files with line counts

- `app/services/repo_index.py`
  - In-memory per-repo index cache
  - Concurrency-safe indexing lock per repo key

- `app/services/retrieval.py`
  - Ranks relevant files for a question
  - Builds limited context chunks for model input

- `app/services/llm_client.py`
  - Calls xAI Grok via `xai-sdk`
  - One call for answer
  - Separate call for audit
  - Supports `MOCK_LLM_MODE=true` for deterministic offline/demo outputs

- `app/services/audit.py`
  - Extracts citations from answer text
  - Verifies citation existence and line ranges
  - Builds snippet payload for auditor context
  - Detects claim lines without inline citations

- `app/services/memory.py`
  - In-memory session memory
  - Tracks turns and claim summaries
  - Heuristic contradiction signals across turns

### Shared layer

- `app/schemas.py`
  - Request/response models and envelope models

- `app/utils/constants.py`
  - Shared constants (regexes, limits, prompts, etc.)

- `app/utils/responses.py`
  - Standardized API envelope helpers

- `app/exceptions/handlers.py`
  - Global exception-to-envelope mapping

---

## Request flow (`POST /api/chat`)

1. Validate request (`repo_url`, `question`, optional `session_id`).
2. Ensure repo is indexed (or reuse cache).
3. Build retrieval context from top-ranked files.
4. Call answer model (xAI).
5. Parse citations from answer text.
6. Verify citations against indexed files and line ranges.
7. Call independent auditor model with:
   - question
   - answer
   - citation checks
   - extracted snippets
   - prior claim summary
8. Apply local trust adjustments (invalid citations, uncited claim lines, contradictions).
9. Store turn and claims in session memory.
10. Return standardized envelope:
    - `success`
    - `statusCode`
    - `message`
    - `data`
    - optional `error`

---

## Why answer + audit are separate

The brief requires that self-scoring inside the same generation prompt does not count as a trust signal.

This repo addresses that by:

- generating answer in one model call
- auditing in a separate model call with a separate prompt/context
- adding programmatic citation checks as a non-LLM guardrail

---

## Current scope and limitations

- Public GitHub repositories only
- In-memory cache/session state (not persistent across restarts)
- Retrieval is lexical heuristic, not embedding/vector-based
- Contradiction detection is heuristic (string-level), not full semantic claim graphs

---

## How to run quickly

1. Install deps (`poetry install`)
2. Set env (`XAI_API_KEY` required)
3. Run:

```bash
poetry run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

4. Open:
   - UI: `http://localhost:8000/`
   - Swagger: `http://localhost:8000/docs`
