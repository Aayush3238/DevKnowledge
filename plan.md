# DevKnowledge — Implementation Plan

**Status: M0 (Research & Architecture) — design deliverables complete, awaiting review.**
No application code has been written. Nothing below beyond M0 is implemented or verified.

---

## 1. Product definition (one paragraph)

DevKnowledge is a repository-aware code intelligence platform. A developer connects a GitHub repository, the platform indexes it into symbol-aware code chunks plus a relationship graph, and the developer can then ask grounded questions, search with hybrid retrieval, explore dependencies, and run bounded investigations. Answers must be traceable to file and line references. The product is a developer tool, not a general chatbot.

## 2. Engineering principles (non-negotiable)

1. Grounding over fluency: every claim in an answer is either sourced, explicitly labelled inference, or explicitly unverifiable.
2. Repository content is untrusted data — never executed, never placed in a privileged prompt position.
3. No tenant data crosses repository/workspace boundaries in retrieval.
4. Everything that can be measured is measured (retrieval metrics, latency, tokens) before claims are made.
5. Small, reviewable increments. Each milestone has an exit criterion that is actually run.
6. Providers are replaceable behind interfaces; no provider-specific logic leaks into business logic.
7. Secrets live in the environment / a secret manager, encrypted at rest, never in the frontend.

## 3. Milestone map

| ID | Milestone | Status | Exit criterion (verifiable) |
|----|-----------|--------|------------------------------|
| M0 | Research & architecture | **Complete (design only)** | 5 design documents written and reviewed |
| M1 | Project foundation | **Partially completed** — all local checks pass; container startup unverified (Docker unavailable here) | `docker compose up` brings API + web + DB + Redis + worker; `/health/live`, `/health/ready` pass; CI runs lint + unit tests |
| M2 | Auth & GitHub integration | **Partially completed** — 36 local tests pass; live GitHub OAuth callback unverified (no credentials) | Register/login/OAuth flow tested; session cookie is httpOnly; token never appears in any API response; authorization tests pass |
| M3 | Repository ingestion | **Partially completed** — 41 tests pass; live GitHub download and Gemini embeddings unverified | A real public repo is indexed; symbol extraction and chunk metadata asserted in integration tests; re-running is idempotent |
| M4 | Retrieval & RAG | **Partially completed** — 47 tests pass; eval baseline and live Gemini answers not recorded | Semantic/keyword/hybrid/rerank all exercised in tests; citations validated against retrieved context; eval baseline recorded |
| M5 | Architecture intelligence | **Partially completed** — 50 tests pass; UI explorer deferred to M8 | Dependency graph, route discovery, impact analysis computed from a real repo and exposed in UI |
| M6 | Incremental indexing | **Partially completed** — 55 tests pass; live GitHub webhook not delivered | Signed webhook accepted, forged rejected; duplicate delivery is a no-op; only changed files are re-embedded |
| M7 | Agentic investigation | **Partially completed** — 58 tests pass; no live LLM tool-calling used | Bounded tool loop with step/token limits; injection fixture in a repo file cannot alter instructions; fallback to plain RAG works |
| M8 | Product polish | **Partially completed** — build/lint/typecheck pass; landing/auth visually checked; authenticated flows not exercised (no running API locally) | All 10 screens implemented; Playwright walkthrough of the main flows; empty/loading/error states verified |
| M9 | Testing, evaluation, deployment | **Partially completed** — 63 tests pass, eval report committed, Render Blueprint ready; live deploy verification pending | Full test suite green; reproducible eval report committed; production Docker config documented |

Status legend: Completed / Partially completed / Not implemented / Blocked.

### M8 verification results (2026-12-20)

| Check | Result |
|-------|--------|
| `npm run typecheck` / `lint` / `build` | clean; 6 routes generated |
| Playwright: landing + auth pages | rendered correctly |
| Playwright: authenticated dashboard/chat/architecture flows | **not exercised** — API was not running locally |
| Docker-based end-to-end walkthrough | **not run** — Docker unavailable |

### M7 verification results (2026-12-20)

| Check | Result |
|-------|--------|
| `pytest -q` | 58 passed |
| Tool whitelist and unsafe path rejection | tested |
| Injection fixture cannot trigger disallowed tools or extra steps | tested |
| Budget enforcement and RAG fallback | tested |
| Native Gemini function calling | **not used** — deterministic bounded planner instead |

### M6 verification results (2026-12-20)

| Check | Result |
|-------|--------|
| `pytest -q` | 55 passed |
| Signature verification (valid/forged/wrong secret) | tested |
| Duplicate delivery via Redis + DB unique key | tested |
| Compare-based change detection and targeted re-index | tested with stubs |
| Deleted-file pruning and commit SHA update | tested |
| Retry endpoint | tested |
| Live GitHub webhook delivery | **not tested** — no webhook secret/endpoint exposed |

### M5 verification results (2026-12-20)

| Check | Result |
|-------|--------|
| `pytest -q` | 50 passed |
| Graph / tree / overview from indexed fixture | tested |
| Call-flow and impact analysis | tested |
| Endpoint discovery and tool endpoints | tested |
| React Flow UI explorer | **not implemented** — M8 |

### M4 verification results (2026-12-20)

| Check | Result |
|-------|--------|
| `pytest -q` | 47 passed |
| `ruff check .` / `mypy` | clean |
| Keyword / semantic / hybrid retrieval traces | tested |
| RRF fusion and invalid-citation downgrade | tested |
| Conversation history, grounded answers, SSE events | tested |
| Live Gemini generation and eval metrics | **not tested** — deterministic offline provider used |

### M3 verification results (2026-12-11)

| Check | Result |
|-------|--------|
| `pytest -q` | 41 passed |
| `ruff check .` / `mypy` | clean |
| Tarball extraction with unsafe/binary/ignored files | tested |
| Tree-sitter symbol + import extraction (Python, TypeScript) | tested |
| Chunk metadata and line bounds | tested |
| Pipeline idempotency and changed-file replacement | tested against SQLite |
| Full worker job with stubbed GitHub/embeddings | tested end to end |
| Live GitHub tarball download | **not tested** — stubbed HTTP transport |
| Live Gemini embeddings | **not tested** — deterministic offline provider used in tests |

### M2 verification results (2026-12-10)

| Check | Result |
|-------|--------|
| `pytest -q` | 36 passed |
| `ruff check .` / `mypy` | clean |
| Register / login / logout / CSRF | tested against in-memory SQLite |
| Role authorization + cross-workspace isolation | tested |
| OAuth callback with stubbed GitHub HTTP | tested; token stored encrypted |
| GitHub rate-limit and private-repo handling | tested with stubs |
| Live GitHub OAuth with real credentials | **not tested** — no credentials used |
| Live Docker/PostgreSQL/Redis | **not tested** — Docker unavailable |

### M1 verification results (2026-12-08)

| Check | Result |
|-------|--------|
| `pytest -q` | 17 passed |
| `ruff check .` | clean |
| `mypy apps/api/devknowledge` | clean (15 files) |
| `alembic upgrade head --sql` | exit 0 (189 lines of SQL) |
| Web `tsc --noEmit` | clean |
| Web `eslint .` | clean |
| Web `next build` | success (static routes generated) |
| Compose / CI YAML parse | valid |
| `docker compose up` | **not run** — Docker unavailable in this environment |

## 4. Milestone detail

### M0 — Research and architecture (current)
- [x] Analyze product vision and derive requirements
- [x] Identify architectural challenges and risks
- [x] Compare proposed technology choices (see `technical-decisions.md`)
- [x] Design high-level architecture and component boundaries (see `architecture.md`)
- [x] Design normalized PostgreSQL schema with pgvector (see `database-schema.md`)
- [x] Define API boundaries and contracts (see `api-design.md`)
- [x] Write milestone plan and risk register (this file)
- [x] Define testing and AI evaluation methodology (see `testing.md`)
- [ ] **Review by product owner → then proceed to M1**

### M1 — Project foundation
- Monorepo layout: `apps/web` (Next.js), `apps/api` (FastAPI + ARQ worker), `packages/contracts` (generated TS types from OpenAPI), `infra/docker`, `docs/`, `tests/`.
- Python: FastAPI, Pydantic v2, SQLAlchemy 2.0 async, Alembic, ARQ, Redis, `cryptography`, `httpx`, structlog/pydantic-logging.
- Frontend: Next.js App Router, TypeScript strict, Tailwind, a small in-house component layer (shadcn-style primitives), React Query for server state.
- Docker Compose: postgres (pgvector image), redis, api, worker, web, optional ollama profile.
- Config via Pydantic Settings; health endpoints; CI (ruff, mypy, pytest, tsc, eslint).
- **Exit:** containers healthy, migrations apply, CI green, health endpoints documented.

### M2 — Authentication and GitHub integration
- Email/password registration + login with argon2id hashing; opaque session token in httpOnly/Secure/SameSite cookie, server-side session table, rotation on login, logout revocation.
- GitHub OAuth (state in Redis, PKCE where supported), encrypted token storage, minimal scopes, public repos first.
- Workspace CRUD + membership roles (`owner`, `admin`, `member`, `viewer`).
- Repository connection flow; GitHub repo listing with caching and rate-limit handling.
- **Exit:** auth + authorization tests pass; no secret is returned to the client; OAuth callback tested with a stub provider.

### M3 — Repository ingestion
- Fetch: GitHub API for metadata/tree/compare; codeload tarball for full content (single request, avoids thousands of blob calls); concurrency + backoff + rate-limit budget.
- Filter: ignore binaries, vendored/generated/lockfiles by default, size and path limits, symlink rejection.
- Parse: Tree-sitter for JS/TS/Python/Java/C++/Go; structure-aware chunkers for JSON/Markdown/YAML.
- Extract: functions, classes, methods, imports, signature, docstring, parent relationships, line ranges.
- Chunk: symbol-first chunks with line windows, overlap for long bodies, file summary chunks; content hashing.
- Embed: batched calls through `EmbeddingProvider`; persist chunks, embeddings, symbols, relationships.
- Job orchestration: full index job with stage-level progress events; idempotent by content hash + commit SHA.
- **Exit:** a real public repository indexed end to end; tests assert chunk metadata, symbol counts, and re-run idempotency.

### M4 — Retrieval and RAG
- PostgreSQL FTS (`tsvector`, weighted fields) + `pg_trgm` for identifiers; pgvector HNSW for semantic.
- Reciprocal Rank Fusion for hybrid; cross-encoder reranker on top candidates; token-budgeted context builder.
- LLM provider abstraction with streaming, structured output, and tool-call capability.
- Citation format `[path:start-end]`; post-generation validation against retrieved context; answer JSON with `source` / `inference` / `unknown` claim kinds.
- Conversations and message history; follow-up query rewriting.
- **Exit:** all retrieval modes tested; fabricated-citation fixture rejected; baseline eval metrics committed.

### M5 — Architecture intelligence
- Relationship graph from imports, calls, inheritance, route definitions, model usage.
- API endpoint extraction (framework-aware: FastAPI, Express, Django, Spring hints).
- Graph API + React Flow explorer; click-through to Monaco code view at exact lines.
- Tools: architecture explanation, code flow tracing, dependency impact analysis, symbol search, endpoint discovery.
- **Exit:** graph and tools verified against a real repository with known structure.

### M6 — Incremental indexing
- GitHub webhook endpoint with HMAC-SHA256 verification, secret from environment.
- Delivery dedupe (Redis SETNX + DB unique constraint), commit-order check via GitHub compare.
- Changed/added/deleted file detection; targeted re-parse and re-embed; stale chunk deletion; retry with backoff and dead-letter status.
- **Exit:** forged signature rejected; duplicate delivery no-op; unit test proves only changed files re-embedded.

### M7 — Agentic investigation
- Bounded tool loop: max steps, max tool calls, token/time budget, allowed-tool list, read-only tools only.
- Tools: search_code, find_symbol, find_references, read_file, trace_call, inspect_dependencies, list_routes.
- Prompt injection defenses: untrusted-output delimiters, instruction hierarchy, no side-effecting tools, path allowlist, output caps.
- Structured investigation result: steps taken, evidence, claims with citations, unresolved questions.
- **Exit:** injection fixture cannot change behaviour; limit enforcement tested; deterministic RAG fallback verified.

### M8 — Product polish
- Landing, auth, dashboard, repo connect, indexing progress, repo overview, chat, architecture explorer, search, settings.
- Loading/empty/error states, accessible components, responsive layouts, keyboard navigation.
- Use Stitch MCP for design exploration if available; use Playwright MCP to inspect and test the implementation.
- **Exit:** Playwright walkthrough of all primary flows; screenshots reviewed; no console errors.

### M9 — Testing, evaluation, deployment
- Unit, integration, API, auth, authorization, job, webhook, incremental, and E2E tests.
- Reproducible eval scripts; P@K, R@K, MRR, faithfulness, citation correctness, context relevance, latency, tokens.
- Compare keyword vs vector vs hybrid vs hybrid+rerank with recorded numbers.
- Security review, production Docker config, runbook, documentation updates.
- **Exit:** suite green, eval report committed, deployment documented.

## 5. Dependencies between milestones

```
M0 ──> M1 ──> M2 ──> M3 ──> M4 ──> M5 ──> M6 ──> M7 ──> M8 ──> M9
                │             │       │
                └─ GitHub     └─ eval └─ webhook
                   credentials   set      secret
```
M5 depends on the symbol/relationship model from M3. M6 depends on the job framework from M1/M3 and on content hashing from M3. M7 depends on retrieval tools from M4/M5. M8 depends on all API surfaces being stable.

## 6. Risk register

| Risk | Impact | Likelihood | Mitigation |
|------|--------|-----------|------------|
| GitHub API rate limits during full import | High | High | Tarball download for full content; metadata via GraphQL/REST with budget, ETag caching, exponential backoff, per-repo concurrency cap |
| AST parsing errors on unusual syntax | Medium | High | Tree-sitter error-tolerant parsing; record parse errors in chunk metadata; never fail whole job on one file |
| Hallucinated citations | High | Medium | Retrieval-only context, structured claims, post-generation citation validation against retrieved chunks, eval gate |
| Embedding model dimension changes | Medium | Medium | `embedding_profiles` registry + re-embed job; no in-place dimension mutation |
| Multi-tenant leakage via ANN filter | High | Low | Mandatory `repository_id` predicate in repository layer + authorization tests + eval fixture with two repos |
| Webhook ordering / duplicate delivery | Medium | High | Delivery ID dedupe + compare-based ancestor check + idempotent file-level writes |
| Prompt injection in repository files | High | Medium | Untrusted delimiters, no side-effecting tools, path allowlist, output caps, red-team fixture |
| Next.js ↔ FastAPI cookie boundaries locally | Medium | Medium | Same-origin via Next.js rewrites in dev; documented production path routing |
| Scope creep into microservices | Medium | Medium | Modular monolith; split only with measured bottleneck |
| Hosted API key exposure / rate limits | Medium | Medium | Gemini key supplied by user but not persisted in the repo; env-only, rotated after chat exposure; local Ollama fallback; batching + backoff |

## 7. Definition of done for the whole project

- A real public GitHub repository can be connected and indexed from the UI.
- Search and chat return answers with valid file/line citations.
- Architecture explorer renders real dependency data.
- Incremental indexing is exercised by a signed test webhook.
- Tests are run and results recorded; eval metrics are measured, not asserted.
- `README.md` contains working setup instructions; architecture docs match the code.
- Known limitations are listed explicitly rather than hidden.

## 8. Out of scope for the first production target

- Private repositories via GitHub App (architecture supports it, implementation deferred).
- Multi-region deployment, Kubernetes, event-sourced audit log, fine-grained RBAC beyond workspace roles.
- Autonomous unlimited agents, code execution, write-back to repositories.
- Billing, teams SSO/SAML, public sharing of conversations.

## 8.1 Confirmed scope decisions (2026-12-08)

1. **Public repositories only** for the first release. The GitHub repo listing filters `private == false`; the API rejects private repos with `PRIVATE_REPO_NOT_SUPPORTED` (409). Schema and connection types still accommodate private repos so M6+ can add them without a migration.
2. **Gemini is the hosted AI provider** for M3/M4 evaluation, with local Ollama as offline fallback. Key supplied by the user via environment variable only — never stored in source, docs, or logs. Because the key was shared in chat, rotate it in Google AI Studio before using it in a live environment.
