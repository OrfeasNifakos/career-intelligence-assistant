# Career Intelligence Assistant

Analyse a resume against several job postings and ask questions about fit, skill gaps,
experience alignment and interview preparation.

> Status: upload, the fit matrix with job comparison, hybrid retrieval and cited chat work
> end to end. The eval harness and tracing are not implemented yet.

## Quick setup

Prerequisites: Docker with Compose.

```bash
cp .env.example .env   # then set ANTHROPIC_API_KEY
docker compose up --build
```

- Web app: http://localhost:3000
- API: http://localhost:8000 (interactive docs at `/docs`)

### Running without Docker

```bash
# backend
cd backend && uv sync && uv run uvicorn app.main:app --reload

# frontend
cd frontend && npm install && npm run dev
```

### Checks

```bash
cd backend && uv run pytest -q && uv run ruff check . && uv run mypy app
cd frontend && npm run lint && npm run build
```

## Architecture overview

```
Browser ──> Next.js (frontend/) ──> FastAPI (backend/) ──> Postgres + pgvector
                                          │
                                          └──> LLM provider
```

Backend layers: `api` (HTTP) -> `services` (use cases) -> `domain` (entities, ports), with
`infrastructure` providing the database, LLM and embedding adapters.

<!-- The sections below are for the author to write in their own words. -->

## Productionising and deploying on a hyper-scaler

_TODO_

## RAG / LLM approach and decisions

_TODO: LLM, embedding model, vector database, orchestration, prompt and context management,
guardrails, quality, observability. Options considered and final choice for each._

## Key technical decisions

_TODO_

## Engineering standards followed (and skipped)

_TODO_

## How I used AI tools

_TODO_

## What I would do differently with more time

_TODO_

## Screenshots

_TODO_
