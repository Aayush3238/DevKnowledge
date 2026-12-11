# DevKnowledge — Progress Log

Updated: 2026-12-08 (M0)

## Current status

| Milestone | Status | Notes |
|-----------|--------|-------|
| M0 Research & architecture | **Completed (design only)** | 8 documents written; awaiting review |
| M1 Project foundation | **Partially completed** | Backend + web scaffold, migration, health endpoints, tests, Docker config and CI written. All local checks pass: 17 pytest tests, ruff, mypy, offline migration, web typecheck/lint/build. Container startup unverified (Docker unavailable). |
| M2 Auth & GitHub | **Partially completed** | Registration/login/session/CSRF, GitHub OAuth service, encrypted tokens, workspaces/roles, repo connection. 36 tests pass; live OAuth unverified. |
| M3 Ingestion | **Partially completed** | Tarball fetch/filter, Tree-sitter parsing, chunking, embeddings abstraction, persistence, worker job, job status API. 41 tests pass; live GitHub/Gemini unverified. |
| M4 Retrieval & RAG | Not implemented | Blocked on M3; local provider defaults planned |
| M5 Architecture intelligence | Not implemented | Blocked on M3 |
| M6 Incremental indexing | Not implemented | Blocked on M1/M3; webhook secret needed for real test |
| M7 Agentic investigation | Not implemented | Blocked on M4/M5 |
| M8 Product polish | Not implemented | Blocked on all API surfaces |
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

- No retrieval, chat, architecture explorer, agent or webhook features.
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

## Decisions resolved (2026-12-08)

- Hosted AI provider: **Gemini** key supplied for M3/M4 evaluation, with local Ollama fallback. Key is not stored in the repository, docs, or logs; it must be rotated in Google AI Studio because it was shared in chat.
- Repository scope: **public repositories only** in the first release; private-repo support deferred without a schema change.

## Blockers / decisions needed from product owner

1. Approval of the M0 architecture before M1 implementation begins.
2. Target deployment environment for the final demo.
3. Any brand/visual guidelines for the UI (M8).

## Next action

Wait for M0 review. On approval, implement M1 (project foundation, health endpoints, Docker Compose, CI) and run the stated exit checks before touching M2.
