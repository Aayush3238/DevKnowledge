# DevKnowledge — Technical Decisions (ADRs)

**Status:** Proposed. Each decision states context, options, decision, consequences, and what would change it. "Unverified" means no implementation or benchmark exists yet.

---

## ADR-001 — Modular monorepo, not microservices

**Context:** The product spans web, API, workers, ingestion, retrieval, and AI orchestration. Microservices would add deployment and debugging overhead with no measured need.

**Decision:** One repository with `apps/web`, `apps/api` (including the ARQ worker package), `packages/contracts` (generated types), `infra/`, `docs/`. Services are Python packages with enforced dependency direction: `routes → services → repositories/db`; `ai` and `retrieval` never import route modules.

**Alternatives:** Separate repos (worse coordination); microservices from day one (operational cost, distributed debugging).

**Consequences:** Fast iteration and simple local development. Split points are pre-identified: ingestion worker, embedding service, and (if needed) search service.

**Revisit when:** a single component needs independent scaling or deploy cadence measured in production.

---

## ADR-002 — Next.js frontend + FastAPI backend with a same-origin dev proxy

**Context:** Need SSR-friendly landing/auth pages, a rich IDE-like workspace, and a Python AI/ingestion backend.

**Decision:** Next.js App Router (TypeScript strict, Tailwind) for UI; FastAPI for all domain logic and API. In development, Next.js rewrites `/api/*` to the API container so cookies are same-origin. Production uses path-based routing at the reverse proxy. OpenAPI is the contract; TS client types are generated.

**Alternatives:** Vite SPA (simpler but weaker landing/auth and no SSR); Next.js route handlers as the backend (would split domain logic across runtimes); pure server-rendered Python templates (poor interactive UX).

**Consequences:** Two runtimes locally, managed by Docker Compose. Cookie/CSRF configuration must be tested early (M1/M2).

---

## ADR-003 — PostgreSQL + pgvector + full-text search instead of a separate search engine

**Context:** Need keyword search, vector search, metadata filtering, and transactional consistency over derived code data.

**Decision:** Use PostgreSQL 16 with `pgvector` (HNSW, cosine), `pg_trgm`, and generated `tsvector` columns. Keyword and semantic retrieval are separate services behind a common `Retriever` protocol.

**Alternatives:** Elasticsearch/OpenSearch (better scoring and scale, extra service and sync complexity); vector DB only (no keyword/identifier recall); vector DB + search engine (highest ops cost).

**Consequences:** One database for all data, simpler correctness and transactions. Known limit: ANN + tenant post-filter and complex BM25 tuning. A `SearchProvider` interface makes migration possible.

**Revisit when:** benchmark shows unacceptable ANN latency with tenant filters, or > ~10M chunks / advanced scoring requirements.

---

## ADR-004 — ARQ (Redis) for background jobs, not Celery

**Context:** Ingestion is async I/O heavy (GitHub calls, embedding batches, DB writes). Need retries, concurrency limits, progress, dedupe.

**Decision:** ARQ workers with Redis as broker. Job status lives in `indexing_jobs` (DB) as the source of truth; Redis holds queue state, dedupe keys, rate-limit counters, and progress pub/sub.

**Alternatives:** Celery (mature, more features, sync-first, heavier ops/flower); Dramatiq (middle ground); in-process asyncio tasks (lost on restart).

**Consequences:** Async-native code, no sync/async bridge, small footprint. Fewer built-in observability tools, so we add structured job logs + DB status. Retries are explicit and idempotent.

**Revisit when:** advanced routing, cron, or fleet monitoring needs outweigh simplicity.

---

## ADR-005 — Tree-sitter for source parsing; structure-aware chunkers for non-code

**Context:** Naive character chunking loses function boundaries, symbol names, and relationships — the product's core differentiator.

**Decision:** Tree-sitter grammars for JS/TS/Python/Java/C++/Go. Extract symbols, imports, line ranges from the AST. JSON: top-level objects/arrays; Markdown: heading sections; YAML: document/key blocks. Tree-sitter runs in-process and never executes code.

**Alternatives:** Language-specific parsers (higher fidelity per language, high maintenance); regex heuristics (fragile); LLM-based extraction (slow, costly, non-deterministic).

**Consequences:** Uniform query interface and error-tolerant parsing. Parse errors are recorded per file, not fatal to the job. Tree-sitter's partial parses are acceptable; exact semantic resolution of dynamic imports is not guaranteed and is marked low confidence.

---

## ADR-006 — Hybrid retrieval with Reciprocal Rank Fusion + cross-encoder reranking

**Context:** Semantic search misses exact identifiers; keyword search misses paraphrases. Need both plus explainability.

**Decision:** Run keyword (tsvector + trigram) and semantic (pgvector) retrieval in parallel over the same repository scope, fuse with RRF (k=60), dedupe, expand line context, then rerank top ~30 with a cross-encoder (local by default). Persist per-stage scores in `retrieval_trace`.

**Alternatives:** Weighted linear score fusion (requires score normalization and tuning); keyword-only (poor natural language); vector-only (poor exact identifier recall); LLM reranking (higher latency/cost).

**Consequences:** RRF avoids score-scale tuning; reranking improves precision at the cost of latency. Every result carries visible stage scores. The eval harness must compare all four strategies — hybrid+rerank is a hypothesis, not an assumption.

**Revisit when:** eval shows reranking does not improve P@K/MRR enough to justify latency.

---

## ADR-007 — Provider abstraction with local-first defaults

**Context:** No guaranteed paid API keys. The system must still be demonstrable and replaceable.

**Decision:** Three protocols: `EmbeddingProvider`, `LLMProvider`, `RerankProvider`. Local implementations via Ollama remain the offline fallback; the intended hosted provider is **Google Gemini** (`google-genai` SDK), a configuration-only swap. Provider-specific prompt formatting stays inside the provider adapter. Model identity and dimension are recorded in `embedding_profiles` / message rows.

**Alternatives:** Hard-wire one hosted vendor (blocks offline demo, vendor lock-in); LangChain abstractions for everything (extra indirection where direct calls are clearer).

**Consequences:** We can build and test without secrets: a deterministic offline embedding provider is used in tests, while production selects Gemini when `GEMINI_API_KEY` and `EMBEDDING_PROVIDER=gemini` are set. Hosted quality and rate-limit behaviour remain **unverified** until the key is exercised. Dimension changes create a new profile + re-embed job rather than mutating data. See ADR-017 for Gemini-specific constraints.

---

## ADR-008 — SSE for streaming, not WebSockets

**Context:** Need live indexing progress and token streaming.

**Decision:** Server-Sent Events for both, with `Last-Event-ID` replay from Redis/DB job state. WebSockets are reserved for a future collaborative feature.

**Alternatives:** WebSockets (bi-directional complexity, proxy buffering issues); polling (wasteful, visibly laggy).

**Consequences:** Simpler infra, HTTP-friendly. SSE cannot send client → server; not needed.

---

## ADR-009 — Opaque server-side sessions and encrypted GitHub tokens

**Context:** Never expose GitHub tokens or model keys to the browser; need revocation.

**Decision:** Random opaque token in an httpOnly/Secure/SameSite cookie; only its SHA-256 stored in `sessions`. CSRF token on state-changing routes. GitHub OAuth tokens encrypted with AES-GCM using an env-provided key, decrypted only inside the GitHub client. Model keys are server-side env vars only. `state` stored in Redis with a 10-minute TTL.

**Alternatives:** JWT access tokens (revocation and secret rotation complexity); localStorage tokens (XSS exposure).

**Consequences:** Session table lookup per request (cached briefly in Redis). OAuth callback must be tested with a stub provider; GitHub integration remains **unverified** until real credentials are present.

---

## ADR-010 — Application-level tenant scoping in v1

**Context:** One workspace must never retrieve another workspace's code.

**Decision:** A dependency resolves `RepositoryContext` and all repository-layer queries require `repository_id` from that context. A test fixture asserts every repo-scoped table is covered. RLS is deferred.

**Alternatives:** PostgreSQL RLS (stronger guarantee, more complex connection/session handling and migrations).

**Consequences:** Correctness depends on disciplined code review plus tests. If a missed predicate ever appears, it is a critical bug. RLS is the planned hardening step.

---

## ADR-011 — Tarball for full import, GitHub API for metadata and diffs

**Context:** A repo with thousands of files would need thousands of blob API calls; rate limits would be exhausted.

**Decision:** Full index: GitHub API for metadata/default SHA, then a single codeload tarball download, extracted in memory. Incremental: compare API for changed paths, fetch only changed blobs. Host allowlist; no user-supplied URLs.

**Alternatives:** `git clone` (needs disk, shell-out attack surface, credential handling); per-blob REST calls (rate-limit heavy); GitHub App installation token (deferred).

**Consequences:** Much lower API usage and faster full imports. Tarball must be size-limited and streamed with path validation (no traversal, no symlinks); binary/generated files filtered. Private repos need authenticated codeload — designed for, not implemented.

---

## ADR-012 — Webhook idempotency and commit ordering

**Context:** GitHub redelivers webhooks and can deliver them out of order.

**Decision:** Verify HMAC first; dedupe with Redis `SETNX` plus a partial unique constraint on `external_delivery_id`; use GitHub compare to reject commits not descending from the indexed SHA; all writes are content-hash keyed upserts.

**Alternatives:** Trust delivery order (incorrect); re-index whole repo per webhook (wasteful).

**Consequences:** Safe retries and targeted work. Stale deliveries are logged and acknowledged, never applied.

---

## ADR-013 — Structured claims and post-generation citation validation

**Context:** LLMs fabricate plausible file names and line numbers.

**Decision:** Generation is constrained to retrieved chunks; output is structured as claims of kind `source | inference | unknown`. Before persistence, every citation is checked against the actual context (chunk id, path, line range). Invalid citations are downgraded to `unknown`. Missing context yields an explicit "not verifiable" answer.

**Alternatives:** Rely on prompt instructions alone (insufficient); free-form answers with manual review (not scalable).

**Consequences:** Slightly more complex streaming (final structured event after token deltas). Eval measures citation correctness explicitly.

---

## ADR-014 — Bounded investigation agent, not an unrestricted agent

**Context:** Multi-step tracing is valuable, but repository content is adversarial input.

**Decision:** Fixed tool whitelist (read-only), max 6 steps / 12 tool calls / 30 s / token budget, output caps, path allowlist, untrusted delimiters around all tool output, no network or code-execution tools, deterministic RAG fallback on failure.

**Alternatives:** General-purpose agent framework with filesystem/shell access (unacceptable risk); no agent (loses flow-tracing value).

**Consequences:** Predictable cost and behaviour; some complex questions remain unresolved and are reported as such. Injection tests are mandatory in M7.

---

## ADR-015 — React Flow for the graph, lazy Monaco for code

**Context:** Need an interactive dependency explorer and a code viewer.

**Decision:** `@xyflow/react` for the interactive graph with bounded depth and node counts; Monaco loaded dynamically only in code-inspection views. In-house small UI primitives instead of a large component kit.

**Alternatives:** D3 (higher effort, more control); Mermaid (static, poor interactivity); Monaco everywhere (large bundle).

**Consequences:** Good IDE feel with controlled bundle size. Graph data comes from the relationship table, never from re-parsing on the client.

---

## ADR-016 — Testing and evaluation built into the design

**Context:** "Retrieval is better" and "answers are grounded" are claims that need evidence.

**Decision:** pytest + httpx for API/integration tests, factory fixtures with small real repositories, Playwright for E2E, and a reproducible eval harness computing P@K, R@K, MRR, faithfulness, citation correctness, context relevance, latency, and tokens. All strategies evaluated on the same dataset.

**Alternatives:** Manual spot checks (not reproducible): testing only happy paths (misses auth/idempotency/injection).

**Consequences:** More upfront test work; honest performance numbers. See `testing.md`.

---

## ADR-017 — Gemini as the hosted provider (with local fallback)

**Context:** The user has supplied a Gemini API key for the AI layer and confirmed that the first release supports **public repositories only**. The design must absorb the key without leaking it or breaking the provider interfaces.

**Decision:**
- `LLMProvider`: Gemini via `google-genai` (streaming, function calling for the bounded agent, structured output via Pydantic `response_schema` for claims/citations). The citation-validation step still runs server-side — structured output does not replace it.
- `EmbeddingProvider`: `gemini-embedding-001` via `embedContent`, with **dimension pinned to 768** in the active `embedding_profiles` row and in the pgvector column/migration. It supports configurable dimensions (128–3072; 768/1536/3072 recommended), has a **2,048-token input limit**, and supports `task_type`/`title`. We use `task_type=RETRIEVAL_DOCUMENT` for chunks and `RETRIEVAL_QUERY` for queries, with batching and retry/backoff.
- `RerankProvider`: **not** from the plain Gemini API — keep the local cross-encoder (or an LLM-based rerank adapter). Vertex AI Ranking API is a separate GCP service and is not part of the first target.
- Key handling: `GEMINI_API_KEY` environment variable, server-side only, never in the browser, never in source/docs, never logged. The key was shared in chat, so it must be rotated in Google AI Studio before live use. Local Ollama providers remain selectable via configuration for offline development.
- Scope: public repos only in v1 — `GET /github/repositories` filters `private == false` and connection of a private repo returns `409 PRIVATE_REPO_NOT_SUPPORTED`. No schema change is needed for private repos later.

**Constraints this imposes on the design:**
1. Chunk content must be token-capped below the 2,048 embedding input limit (planned cap ≈1,500 tokens with overlap); oversized symbols are split into line windows.
2. Embedding batches must respect free-tier rate limits; the existing retry/backoff and per-repo concurrency cap are required, not optional.
3. Sending repository source to a hosted API is a data-handling decision — confirm the API tier's data-retention settings before indexing anything non-public.

**Alternatives:** OpenAI/Voyage embeddings (different dimensions and pricing), Vertex AI (more setup, dedicated reranker), local-only (no hosted quality ceiling but slower/weaker).

**Consequences:** Real quality can be evaluated in M4 using the key; all Gemini claims remain **unverified** until M3/M4 tests and eval runs are executed with it. Switching back to local providers never requires a schema rewrite — only a new `embedding_profile` and re-embed job.

---

## 18. Open questions requiring product-owner input later

1. ~~Which hosted provider has credentials?~~ **Resolved:** Gemini key supplied (rotate before live use).
2. ~~Private repos in the first release?~~ **Resolved:** public only; private deferred.
3. Preferred deployment target (local Docker, single VPS, or managed cloud) for the final demo?
4. Are there brand/visual guidelines for the "premium developer tool" aesthetic?

These do not block M1–M3; local providers and public repos are sufficient to proceed.
