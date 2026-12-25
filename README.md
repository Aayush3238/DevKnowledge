# DevKnowledge

**AI-powered codebase intelligence for developers.** Connect a GitHub repository, index its symbols and dependencies, then ask grounded questions, search code, and explore architecture.

> **Current status: M0 — design phase.** Architecture and API/schema documents are written; application code, containers, and tests do not exist yet. See `progress.md`.

## Documentation

| Document | Contents |
|----------|----------|
| `plan.md` | Milestones M0–M9, exit criteria, risk register |
| `architecture.md` | System context, component boundaries, data flows, scaling |
| `database-schema.md` | PostgreSQL/pgvector schema, indexes, decisions |
| `api-design.md` | REST + SSE contracts, error model, webhooks |
| `technical-decisions.md` | ADRs with alternatives and consequences |
| `testing.md` | Test strategy and AI evaluation methodology |
| `progress.md` | Live implementation status |

## Intended stack

- **Frontend:** Next.js (App Router), React, TypeScript, Tailwind, React Query, React Flow, lazy Monaco.
- **Backend:** Python, FastAPI, Pydantic v2, SQLAlchemy 2.0 async, Alembic, ARQ workers.
- **Data:** PostgreSQL 16 + pgvector + pg_trgm, Redis.
- **AI:** pluggable embedding / LLM / rerank providers; Gemini as the hosted provider (`GEMINI_API_KEY`, env only) with local Ollama fallback; reranking stays local.
- **Infrastructure:** Docker Compose, GitHub OAuth + signed webhooks.
- **Scope:** public repositories only in the first release; private repos deferred.

## Planned repository layout

```
apps/web/            Next.js frontend
apps/api/            FastAPI app + ARQ worker + domain packages
packages/contracts/  OpenAPI-generated TypeScript types
infra/docker/        Docker Compose and deployment config
docs/                design documents (root-level docs listed above)
tests/               cross-cutting test fixtures and eval data
```

## Quickstart (M1 foundation)

```bash
cp .env.example .env          # fill secrets locally; never commit this file
docker compose -f infra/docker/compose.yaml up --build
# API:  http://localhost:8000/health/live
# Ready: http://localhost:8000/health/ready   (needs DB, Redis, applied migration)
# Docs: http://localhost:8000/docs
# Web:  http://localhost:3000
```

Compose runs a one-shot `migrate` service (`alembic upgrade head`) before the API and
worker start. To run the AI models locally, include the optional profile:
`docker compose -f infra/docker/compose.yaml --profile local-ai up`.

Local checks without Docker:

```bash
uv venv .venv
uv pip install --python .venv/Scripts/python.exe -e ".[dev]"
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m ruff check .
.venv/Scripts/python.exe -m mypy apps/api/devknowledge
# migration compile check:
$env:PYTHONPATH="apps/api"; .venv/Scripts/python.exe -m alembic upgrade head --sql
```

Web checks: `cd apps/web && npm install && npm run typecheck && npm run lint && npm run build`.

### Deploy on Render

`render.yaml` is a Render Blueprint covering Postgres + pgvector, Key Value, API, ARQ worker and Next.js.
Follow `docs/deployment-render.md` for the exact GitHub OAuth callback URL, webhook URL, and secrets.

## Honesty note

No feature is described as working until it has been implemented and verified. Integration with GitHub and hosted AI providers will be marked explicitly as unverified until real credentials are available and the flows are tested.
