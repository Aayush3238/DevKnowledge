# DevKnowledge — Progress Log

Updated: 2026-12-08 (M0)

## Current status

| Milestone | Status | Notes |
|-----------|--------|-------|
| M0 Research & architecture | **Completed (design only)** | 8 documents written; awaiting review |
| M1 Project foundation | **Partially completed** | Backend + web scaffold, migration, health endpoints, tests, Docker config and CI written. All local checks pass: 17 pytest tests, ruff, mypy, offline migration, web typecheck/lint/build. Container startup unverified (Docker unavailable). |
| M2 Auth & GitHub | **Partially completed** | Registration/login/session/CSRF, GitHub OAuth service, encrypted tokens, workspaces/roles, repo connection. 36 tests pass; live OAuth unverified. |
| M3 Ingestion | **Partially completed** | Tarball fetch/filter, Tree-sitter parsing, chunking, embeddings abstraction, persistence, worker job, job status API. 41 tests pass; live GitHub/Gemini unverified. |
| M4 Retrieval & RAG | **Partially completed** | Keyword/semantic/hybrid retrieval, RRF, rerank, context builder, citation validation, LLM abstraction, conversations and SSE. 47 tests pass; eval baseline pending. |
| M5 Architecture intelligence | **Partially completed** | Overview/tree/graph, inferred calls, flow tracing, impact analysis, endpoint discovery and tools. 50 tests pass; UI deferred to M8. |
| M6 Incremental indexing | **Partially completed** | Signed webhook, dedupe, compare-based change detection, targeted re-index, deletion pruning, retry. 55 tests pass; live webhook untested. |
| M7 Agentic investigation | **Partially completed** | Bounded read-only tool registry, step/call/time limits, untrusted output wrapping, SSE step streaming, RAG fallback. 58 tests pass. |
| M8 Product polish | **Partially completed** | Landing, auth, dashboard, repo connect/indexing, workspace tabs (overview, chat, search, architecture, investigation, indexing), settings. Web checks pass; landing/auth visually verified. |
| M9 Testing & deployment | Not implemented | Blocked on implementation |

## What was actually done in M0

- Inspected workspace: empty directory, no pre-existing user files to preserve.
- Analyzed the product vision and derived architectural challenges (ingestion scale, grounding, idempotency, tenant isolation, injection defense, embedding lifecycle).
- Compared the proposed technology choices and recorded decisions in `technical-decisions.md` (16 ADRs).
- Designed system architecture, component boundaries, and four core data flows in `architecture.md`.
- Designed the normalized PostgreSQL schema, indexes, constraints, and pgvector usage in `database-schema.md`.
- Defined REST/SSE API boundaries, error model, and webhook contract in `api-design.md`.
- Wrote the milestone plan, exit criteria, and risk register in `plan.md`.
- Defined testing and AI evaluation methodology in `testing.md`.
- Created `README.md` and this progress log.

## What was actually done in M1 (so far)

- Created monorepo layout: `apps/api`, `apps/web`, `packages/contracts`, `infra/docker`, `.github/workflows`.
- Python package with Pydantic Settings (production secret validation), structured JSON logging, request correlation, stable error envelope, async SQLAlchemy engine/session, Redis client, and `/health/live` + `/health/ready`.
- Alembic async environment and `0001_initial_schema` migration: extensions, 8 enum types, 9 tables (identity, workspaces, repositories, connections, indexing jobs, audit), indexes, constraints and `updated_at` triggers. Migration compiles offline (34 DDL statements); it has **not** been applied to a live PostgreSQL instance.
- ARQ worker lifecycle with an intentionally empty job registry (jobs arrive in M3).
- Next.js 16 / React 19 / Tailwind 4 scaffold with same-origin `/api` rewrite for dev; no product screens yet.
- Docker Compose with pgvector, Redis, one-shot migrate service, API, worker, web and optional Ollama profile.
- CI workflow running ruff, mypy, pytest and the migration compile check for API; typecheck/lint/build for web.
- **Verified locally:** `pytest -q` → 17 passed; `ruff check .` clean; `mypy apps/api/devknowledge` clean; `alembic upgrade head --sql` succeeds; YAML for Compose and CI parses.
- **Web verified:** `npm run typecheck` clean; `npm run lint` clean; `npm run build` succeeded with static routes generated. `package-lock.json` committed.
- **Not verified locally:** Docker containers (Docker is not installed in this environment) — `docker compose up`, live PostgreSQL migration application, and Redis connectivity are untested.

## What has NOT been done

- No Docker-based or authenticated-flow browser walkthrough (API/DB not running locally).
- No live PostgreSQL/Redis instance; migration has not been applied to a real database.
- No live GitHub OAuth callback (no credentials) — only stubbed HTTP tests.
- No AI metrics measured; Gemini key not used anywhere.
- No product UI screens (deferred to M8).

## What was actually done in M2

- Argon2id password hashing, opaque server-side sessions (hashed token storage), httpOnly/Secure cookies, session rotation and revocation.
- Double-submit CSRF middleware with `/api/v1/auth/csrf` bootstrap endpoint.
- GitHub OAuth: Redis-stored single-use state, code exchange, account linking, AES-GCM/Fernet encrypted token storage; tokens never serialized to the frontend.
- GitHub REST client with rate-limit detection, public-only filtering, and server-side host allowlist through configuration.
- Workspaces with owner/admin/member/viewer roles; repository connection flow with private-repo rejection and soft disconnect.
- SQLAlchemy ORM models using `with_variant` types so the same code runs on PostgreSQL (production) and SQLite (tests).
- 19 new tests (36 total) covering auth, CSRF, roles, isolation, OAuth stubs, encryption, rate limits, and repo connection.

## What was actually done in M3

- Migration `0002_code_intelligence`: files, chunks, symbols, relationships, embedding profiles, vector embeddings (768 dims, HNSW), API endpoints, FTS and trigram indexes.
- Safe in-memory tarball extraction with path traversal, symlink, binary, size and file-count limits.
- Tree-sitter parsers for Python/JS/TS/Java/C++/Go with symbol kind, qualified names, line ranges, signatures, imports; parse errors are recorded per file and never fail the job.
- Structure-aware chunking: symbol chunks, line windows for oversized symbols, Markdown sections, JSON/YAML key sections, file summaries; token cap below Gemini's 2,048-token input limit.
- `EmbeddingProvider` protocol with deterministic offline provider for tests and Gemini provider (`gemini-embedding-001`, 768 dims, document/query task types) used only when a key is configured.
- Full-index ARQ job with progress stages, failure state, idempotent content-hash based writes, relationship and API-route extraction.
- Repository connect now returns 202 with a `job_id` and enqueues the job; job list/detail and SSE progress endpoints added.
- 5 new ingestion/worker tests (41 total).

## What was actually done in M4

- Migration `0003_conversations` with conversations and messages (claims, citations, retrieval traces, token usage).
- Retrieval: PostgreSQL FTS + trigram / SQLite-compatible keyword search, pgvector cosine search with a Python cosine fallback, RRF fusion, lexical reranker, token-budgeted context builder with deduplication.
- Explainable traces returned with every result (per-candidate keyword/vector/RRF/rerank scores).
- `LLMProvider` protocol with deterministic grounded provider for tests and Gemini adapter; structured claims (`source`/`inference`/`unknown`) and post-generation citation validation that strips unsupported citations.
- Conversation CRUD, message history, sync JSON endpoint and SSE streaming endpoint with `status`/`sources`/`delta`/`answer`/`trace`/`done` events.
- 6 new tests (47 total).

## What was actually done in M5

- Architecture overview, module tree, and React Flow-compatible node/edge graph with root/depth/type filters.
- Call edges inferred from symbol names found in symbol bodies (no code execution), combined with persisted imports/contains edges.
- Execution flow tracing and reverse-dependency impact analysis with depth limits.
- API endpoint discovery from persisted routes plus tool endpoints (`find-endpoints`, `trace-flow`, `impact`, `summarize`).
- 3 new tests (50 total).

## What was actually done in M6

- HMAC-SHA256 webhook verification over raw bytes with constant-time comparison; forged signatures rejected before any state change.
- Delivery-ID dedupe via Redis key plus a database unique constraint; duplicate deliveries return 200 without new jobs.
- Compare-based ancestry check rejects stale/diverged commits; only `ahead` deliveries are processed.
- `incremental_job` re-extracts only changed paths from the head tarball, re-embeds only those files, prunes deleted files, and updates the indexed commit SHA.
- Retry endpoint re-enqueues failed jobs according to their kind.
- 5 new tests (55 total).

## What was actually done in M7

- Read-only tool registry: `search_code`, `find_symbol`, `find_references`, `read_file`, `trace_call`, `inspect_dependencies`, `list_routes`; every result is wrapped as `<untrusted_tool_result>` and capped at 8 KB.
- Bounded planner with 6-step / 12-tool-call / 30-second limits and repository-scoped path validation.
- Structured investigation response (steps, evidence, grounded claims, unresolved items, budget) with SSE step streaming and fallback to plain hybrid RAG.
- 3 new tests (58 total).

## What was actually done in M8

- Typed API client with cookie credentials and CSRF bootstrap; React Query providers; auth guard and workspace switcher.
- Landing, authentication, dashboard, settings and repository workspace screens with tabbed overview, chat (SSE streaming), search (Monaco code viewer), architecture explorer (React Flow), bounded investigation and indexing progress.
- Loading, empty and error states throughout; dark developer-tool styling with restrained accents.
- Added the previously missing `POST /repositories/{id}/search` API and a test (59 backend tests total).
- `npm run typecheck`, `lint`, `build` pass; Playwright snapshot confirmed landing and auth render.

## UI polish (2026-12-22)

- Configured shadcn/ui (free CLI, `base-nova` / Base UI) with dark-first OKLCH tokens and Geist Sans + Geist Mono.
- Added `DESIGN.md` defining typography, palette, spacing and interaction rules; replaced generic card layouts with dense IDE-style surfaces.
- Redesigned landing, auth, dashboard (metrics strip, repository table, recent conversations), settings (members management) and repository workspace (persistent file/endpoint sidebar + tabbed main area).
- Wired clickable citations → Monaco code drawer, dagre layered graph layout with edge-type filters + impact analysis, SSE step streaming for investigations, and score breakdowns in search.

## Render deployment setup (2026-12-25)

- Added `render.yaml` Blueprint: managed Postgres 16 (pgvector), Key Value (Redis-compatible), FastAPI, ARQ worker, Next.js.
- Added runtime API reverse proxy in `apps/web` (`lib/proxy.ts` + route handlers for `/api/*`, `/health/*`, `/webhooks/*`, `/docs`, `/openapi.json`) so cookies stay first-party and `API_UPSTREAM` is configured at runtime without rebuilding the image.
- Normalized managed Postgres `postgresql://` URLs to `postgresql+asyncpg://` in Settings; added `start-api.sh` (runs `alembic upgrade head` then uvicorn on `$PORT`) and `start-worker.sh`.
- Added `docs/deployment-render.md` with exact GitHub OAuth callback and webhook URLs, secrets, and verification steps.
- Fixed remaining mypy typing errors in `eval/metrics.py` and `eval/runner.py`; 63 backend tests pass.

## Live deployment fix (2026-12-28)

- Fixed a production-only bug where `redis.asyncio.Redis` was assumed to have ARQ's `enqueue_job`; API now holds a real `ArqRedis` pool (`app.state.arq_redis`) and all enqueue sites (connect, retry, webhook) use it. Previously DB job rows stayed `queued` with `attempts: 0` while the worker sat idle.

## Decisions resolved (2026-12-08)

- Hosted AI provider: **Gemini** key supplied for M3/M4 evaluation, with local Ollama fallback. Key is not stored in the repository, docs, or logs; it must be rotated in Google AI Studio because it was shared in chat.
- Repository scope: **public repositories only** in the first release; private-repo support deferred without a schema change.

## Blockers / decisions needed from product owner

1. Approval of the M0 architecture before M1 implementation begins.
2. Target deployment environment for the final demo.
3. Any brand/visual guidelines for the UI (M8).

## Next action

Wait for M0 review. On approval, implement M1 (project foundation, health endpoints, Docker Compose, CI) and run the stated exit checks before touching M2.
