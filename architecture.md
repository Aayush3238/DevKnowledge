# DevKnowledge — System Architecture (M0)

**Status:** Design proposal. No implementation exists yet. All diagrams describe the intended target for M1–M9.

---

## 1. Architectural goals and constraints

| Goal | Design consequence |
|------|--------------------|
| Understand code structure, not just text | Symbol-aware parsing and an explicit relationship graph are first-class data, not derived ad hoc at query time |
| Grounded answers | Retrieval is a separate, instrumented stage; generation only sees retrieved evidence; citations are validated |
| Replaceable AI providers | `EmbeddingProvider`, `LLMProvider`, and `RerankProvider` interfaces; business logic depends on protocols, not SDKs |
| Thousands of files | Async ingestion, bounded concurrency, batched embeddings, incremental updates, indexed DB queries |
| Multi-tenant safety | Every repo-scoped query carries a mandatory `repository_id` predicate derived from an authorization dependency |
| Safe with hostile content | Repository files are parsed, never executed; all repo-derived text is treated as untrusted prompt data |
| Reviewable increments | Modular monolith with clear package boundaries; no microservices until a measured bottleneck justifies one |

Non-goals: executing repository code, unlimited autonomous agents, writing back to GitHub, multi-region, generic document RAG.

---

## 2. System context

```mermaid
graph TB
    Dev[Developer / Browser]
    GH[GitHub REST + GraphQL + codeload]
    Webhook[GitHub Push Webhook]
    IdP[GitHub OAuth]
    AI[LLM Provider<br/>local Ollama / hosted]
    Emb[Embedding Provider<br/>local / hosted]
    Rerank[Rerank Provider<br/>cross-encoder / hosted]

    subgraph System[DevKnowledge]
        Web[Next.js Web App]
        API[FastAPI Application]
        Worker[ARQ Indexing Worker]
        PG[(PostgreSQL + pgvector)]
        Redis[(Redis)]
    end

    Dev --> Web
    Web -->|same-origin /api proxy| API
    Dev -->|OAuth redirect| IdP
    IdP -->|callback| API
    GH --> Webhook
    Webhook --> API
    API --> GH
    Worker --> GH
    API --> PG
    Worker --> PG
    API --> Redis
    Worker --> Redis
    API --> AI
    API --> Emb
    Worker --> Emb
    API --> Rerank
```

## 3. Deployment topology (Docker Compose, single host first)

```
web      :3000  Next.js        -> rewrites /api/* to api:8000 in dev
api      :8000  FastAPI        -> HTTP + SSE, health endpoints
worker   n/a    ARQ worker     -> ingestion, embeddings, re-embed, webhook jobs
postgres :5432  pgvector image -> primary data + vectors + FTS
redis    :6379  Redis          -> job queue, rate limits, dedupe, progress pub/sub
ollama   :11434 optional profile -> local LLM / embedding / rerank models
```

Production keeps the same services behind a reverse proxy; only the ingress, TLS, and secret delivery change. No service mesh, no Kubernetes until load requires it.

---

## 4. Backend module boundaries

```
apps/api/devknowledge/
  auth/          # registration, sessions, password hashing, GitHub OAuth callback
  workspaces/    # workspace + membership domain logic
  github/        # GitHub client, rate-limit budget, caching, repo listing
  repositories/  # repository + connection lifecycle, authorization helpers
  ingestion/     # fetch -> filter -> parse -> symbols -> chunk -> embed -> persist
    fetcher.py filter.py parser.py symbols.py chunker.py embedder.py pipeline.py
  retrieval/     # keyword.py semantic.py hybrid.py rerank.py context.py trace.py
  ai/            # providers/ (LLM, embedding, rerank protocols), prompts/, citations/, agent/
  architecture/  # graph builder, route/model detection, impact analysis, flow tracing
  conversations/ # conversation + message persistence, history compaction
  eval/          # datasets, metric computation, reproducible runs
  shared/        # config, db session, errors, security, logging, telemetry, pagination
  main.py        # FastAPI app assembly only — no business logic in routes
```

Rule: **routes call service functions; services own business logic; repositories own SQL.** A route never constructs a SQL query directly and never calls an AI provider directly. This keeps API style and UI concerns out of domain logic.

## 5. Frontend structure

```
apps/web/
  app/                       # App Router: landing, auth, dashboard, repo workspace
  components/ui/             # small design-system primitives (buttons, inputs, panels)
  components/repository/     # file explorer, code viewer, index progress
  components/chat/           # message list, citation cards, streaming composer
  components/architecture/   # React Flow graph, module tree, impact panel
  lib/api-client.ts          # typed client generated from OpenAPI
  lib/query.ts               # React Query keys and cache policies
```

Monaco is lazy-loaded only on code-inspection routes. Graph rendering is isolated behind a dynamic import so the chat bundle stays small.

---

## 6. Core data flows

### 6.1 Full repository ingestion

```mermaid
sequenceDiagram
    participant U as User
    participant API
    participant Redis
    participant W as Worker
    participant GH as GitHub
    participant DB as PostgreSQL

    U->>API: POST /workspaces/{id}/repositories
    API->>GH: get repo metadata, default branch SHA
    API->>DB: create repository + connection + job(queued)
    API->>Redis: enqueue full_index(job_id)
    API-->>U: 202 {job_id}
    W->>Redis: claim job, publish stage=fetch
    W->>GH: download codeload tarball (single request)
    W->>W: extract in memory, filter paths/sizes/binaries
    loop files (bounded concurrency)
        W->>W: Tree-sitter parse -> symbols, imports, line ranges
        W->>W: symbol-aware chunking + content hash
    end
    W->>DB: upsert files, symbols, relationships, chunks (transaction batches)
    W->>Emb: embed chunks in batches
    W->>DB: insert chunk_embeddings, refresh FTS vectors
    W->>DB: job=succeeded, repository=indexed, last_indexed_commit_sha
    W->>Redis: publish stage=done
    U->>API: GET indexing events (SSE) -> progress
```

Key decisions: tarball avoids thousands of blob API calls; parsing is in-memory (no repo code on disk to execute); each stage is retryable; writes are keyed by `(repository_id, path, content_hash)` so a retry cannot duplicate rows.

### 6.2 Retrieval and grounded answering

```mermaid
sequenceDiagram
    participant U
    participant API
    participant DB
    participant R as Reranker
    participant L as LLM

    U->>API: POST /conversations/{id}/messages (query)
    API->>DB: load last N messages, rewrite follow-up query
    par Keyword
        API->>DB: tsvector + trigram search -> ranked ids
    and Semantic
        API->>DB: pgvector ANN over repository_id scope -> ranked ids
    end
    API->>API: Reciprocal Rank Fusion, dedupe, expand line windows
    API->>R: rerank top 30 against query
    API->>API: token-budgeted context builder + retrieval trace
    API->>L: stream answer with strict citation instructions
    L-->>API: tokens + final structured answer
    API->>API: validate every citation against retrieved chunks
    API->>DB: persist message + citations + trace + token usage
    API-->>U: SSE delta events, then done with citations
```

### 6.3 Incremental update (webhook)

```
GitHub push -> POST /webhooks/github
  -> verify X-Hub-Signature-256 (HMAC SHA-256, env secret, constant-time)
  -> delivery_id dedupe (Redis SETNX 24h + DB unique constraint)
  -> enqueue incremental job with before/after SHA
  -> worker: compare SHA ancestry; skip if stale/out of order
  -> compare API -> changed/added/removed paths
  -> per path: hash check, skip unchanged, delete stale chunks/symbols/relationships
  -> re-parse + re-embed only affected files
  -> update last_indexed_commit_sha + job status atomically
```

Idempotency: all writes are `(repository_id, path, content_hash)` upserts; a replayed delivery produces no new chunks and no new embeddings.

### 6.4 Bounded investigation agent

```
query -> plan (LLM structured output, tool whitelist)
  loop max 6 steps / max 12 tool calls / token + time budget:
      tool call -> validation (read-only, path within repo, output cap)
      -> execute against retrieval/DB services
      -> wrap output as <untrusted_tool_result> ... </untrusted_tool_result>
      -> append to scratchpad; never into system prompt
  -> stop when confidence sufficient or budget exhausted
  -> structured answer: steps, evidence, claims[{kind,citations}], unresolved
  -> on error/timeout: fall back to plain hybrid RAG answer
```

There is no code execution tool, no network tool, no write tool, and no cross-repository tool access in a conversation.

---

## 7. Cross-cutting mechanisms

### Configuration
Pydantic Settings reads `.env` / environment: DB DSN, Redis URL, JWT/session secret, GitHub client id/secret/webhook secret, encryption key, provider choices and model names, budgets, timeouts, rate limits. No secret has a production default; startup fails fast in production if one is missing.

### Logging and observability
Structured JSON logs with `request_id`, `user_id`, `workspace_id`, `repository_id`, `job_id`. Log retrieval stage scores and token usage. No tokens, repo file contents, or prompt bodies in logs. A `/health/ready` checks DB, Redis, and migration version.

### Transactions
- Repository metadata + connection + job creation: single transaction.
- Per-file ingestion: batched transactions, each covering files → symbols → chunks in one unit; embeddings inserted in a second batch (embeddings can be retried independently).
- Webhook state update: job row and repository SHA updated in one transaction with a row lock on the repository.

### Error handling
Domain exceptions map to a stable error envelope (see `api-design.md`). Workers record structured error JSON on the job, retry with exponential backoff, and move to `dead_letter` after N attempts. No silent exception swallowing anywhere.

### Caching
Redis caches: GitHub repo list (short TTL, ETag-aware), repository stats, hot retrieval results keyed by `(repo, query_hash, config_hash)`, rate-limit counters. Cache invalidation on successful indexing job.

---

## 8. Security boundaries

```
[Browser] --cookie--> [API auth dependency]
                          |  resolves user, workspace, role
                          v
                 [authorization dependency]
                          |  produces scoped RepositoryContext
                          v
                 [service / repository layer] -- mandatory repo_id filter --> [DB]
                          ^
                 [AI tools] -- read-only, path-allowlisted, size-capped --+
```

- GitHub tokens encrypted with AES-GCM using a key from the environment; decrypted only in the GitHub client inside the API/worker process.
- SSRF: outbound fetches restricted to an allowlist of GitHub hosts; no user-supplied arbitrary URLs.
- Path safety: reject absolute paths, `..`, symlinks, oversized files; parse bytes in memory.
- Prompt injection: repo content and tool results always delimited as untrusted; no system-prompt concatenation; instruction hierarchy documented and tested with a fixture file.
- Rate limiting: per-user and per-IP at the edge/dependency level; outbound GitHub budget tracked in Redis.
- Webhook signature verified before any body parsing beyond raw bytes.

---

## 9. Scalability and known bottlenecks

| Area | First implementation | Bottleneck threshold | Future strategy |
|------|----------------------|----------------------|-----------------|
| Ingestion throughput | 4–8 concurrent files/worker, batched embeddings | >5k files/repo or many repos | More workers, per-repo queues, streaming tarball parse, dedicated embedding service |
| pgvector ANN with tenant filter | HNSW cosine index + `repository_id` predicate; measure post-filter cost | Many large tenants | Partition embeddings by repository, or per-repo IVFFlat, or dedicated vector DB |
| FTS relevance | PostgreSQL tsvector + pg_trgm | Complex scoring / >10M chunks | OpenSearch with a retrieval-provider interface |
| LLM latency | SSE streaming, context budget | High concurrency | Response caching, smaller models for classification, request queueing |
| Graph traversal | Precomputed relationship tables | Deep recursive queries | Graph materialization table / cached adjacency |
| Web UI data | React Query + pagination | Large file trees | Virtualized tree, incremental graph loading |

Deliberately deferred: microservices, Kubernetes, message broker beyond Redis, separate search cluster, multi-region.

---

## 10. Major technical challenges (ranked)

1. **Symbol-aware chunking that stays faithful to code** — line ranges, overlap, nested symbols, imports, and docstrings must survive parsing and be queryable.
2. **Grounded generation with verifiable citations** — requires structured answers plus post-generation validation, not just a prompt.
3. **Incremental, idempotent indexing under unordered webhooks** — dedupe, ancestry checks, deletion handling.
4. **Hybrid retrieval quality measurement** — RRF + reranking must be justified by eval numbers, not assumption.
5. **Multi-tenant ANN filtering** — correctness first, performance measured.
6. **Prompt injection from repository files** — architectural containment, not just prompt wording.
7. **Embedding model lifecycle** — dimension changes must not corrupt an existing index.

---

## 11. Document map

- `plan.md` — milestones, status, risks, exit criteria
- `architecture.md` — this document
- `database-schema.md` — tables, indexes, constraints, schema decisions
- `api-design.md` — endpoints, contracts, error model, SSE, webhooks
- `technical-decisions.md` — ADRs with alternatives and consequences
- `testing.md` — test strategy and AI evaluation methodology
- `progress.md` — live status
- `README.md` — entry point and setup (to be filled as implementation lands)
