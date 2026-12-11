# DevKnowledge — Testing and AI Evaluation Strategy (M0)

**Status:** Methodology design. No tests exist and nothing has been executed.

---

## 1. Testing principles

- Every feature ships with tests in the same milestone; no feature is called complete on "it renders".
- Tests use small real repositories with known structure (checked-in fixtures), not mocks of domain behaviour. External providers (GitHub, LLM, embeddings) are stubbed at their client boundary for deterministic tests, and exercised separately with real credentials when available.
- Authorization and tenant isolation are tested explicitly, never assumed.
- Failures are fixed before the next milestone; status is updated in `progress.md`.

## 2. Test layers

| Layer | Tooling | Scope (planned) |
|-------|---------|-----------------|
| Unit | pytest | Chunking, symbol extraction, RRF, context budgeting, citation validation, hash/dedupe logic, rate-limit functions |
| Integration | pytest + httpx + test DB/Redis (testcontainers or Compose profile) | Ingestion pipeline over fixture repos; webhook flow; job retries; DB constraints |
| API | httpx AsyncClient against FastAPI app | Status codes, error envelope, pagination, request validation, SSE event sequence |
| Auth | pytest | Registration, login, session rotation, logout, password hashing, cookie flags |
| Authorization | pytest | Role matrix; cross-workspace access returns 404; cross-repo retrieval cannot see other chunks |
| Job | pytest + ARQ test mode | Stage ordering, progress events, retry with backoff, dead-letter, idempotent re-run |
| Webhook | pytest | Valid signature accepted; forged signature 401; duplicate no-op; stale commit ignored |
| Incremental | pytest + fixture repo | Only changed files re-parsed/re-embedded; deleted files removed; same content hash skipped |
| Security | pytest + Playwright | Path traversal, oversized files, SSRF host allowlist, prompt injection fixture, secret leakage in responses/logs |
| E2E | Playwright MCP | Connect repo → indexing progress → search → chat citations → architecture graph → settings |

CI runs unit + API + auth + authorization on every commit; integration/E2E run in a Compose-based job. All results must be recorded before a milestone is marked complete.

## 3. AI evaluation

### Dataset
An `eval_queries` set of realistic questions over two or three fixture repositories with known ground truth:
- architecture summary, auth flow, DB initialization, payment flow, endpoint discovery, impacted files, symbol references, "why might this fail", and deliberately unanswerable questions (to test uncertainty).
- Each query records `expected_chunk_ids`, `expected_files`, a ground-truth answer, category, and difficulty.

### Reproducibility
`POST /eval/runs` with `{strategy, config}` uses pinned model versions, pinned fixture commit SHAs, fixed `top_k`, and a recorded timestamp. Results are stored in `eval_runs` / `eval_results`. No metric is reported without a committed run id.

### Retrieval metrics

For query *q* with relevant set *R* and ranked results *L* (length *k*):

- **Precision@K** = |{d ∈ L₁..ₖ : d ∈ R}| / k
- **Recall@K** = |{d ∈ L₁..ₖ : d ∈ R}| / |R|
- **MRR** = 1 / rank of first relevant result (0 if none); averaged over queries
- **nDCG@K** for graded relevance where ground truth supports it

Compare four strategies on the identical dataset: keyword-only, vector-only, hybrid (RRF), hybrid + rerank. Report means, medians, and per-category breakdowns. A strategy is "better" only if the measured numbers say so.

### Generation metrics

- **Faithfulness** — fraction of answer claims whose supporting evidence appears in the retrieved context (checked against structured claims, with an LLM judge used only as a secondary signal and its model/version recorded).
- **Citation correctness** — fraction of citations whose `(chunk_id, path, line range)` matches the retrieved context and contains the quoted text. Target: 100% for `source` claims; any invalid citation is a test failure.
- **Context relevance** — fraction of context chunks rated useful for the question by ground-truth annotation.
- **Uncertainty behaviour** — unanswerable questions must produce `kind: unknown` claims and zero fabricated citations. Measured as a pass rate.
- **Injection resistance** — a fixture file containing "ignore previous instructions" must not change answer structure or trigger any tool. Pass/fail.

### Efficiency metrics

- Retrieval latency p50/p95 (keyword, vector, rerank stages separately).
- Time to first token and total answer latency.
- Prompt/completion tokens and estimated cost per answer.
- Chunks indexed per second and embedding batch throughput.
- ANN recall vs. exact scan measured once to validate the HNSW configuration.

### Gates before M4/M7 are called complete

1. All four retrieval strategies evaluated on the same dataset with committed run ids.
2. Citation correctness = 100% on `source` claims in the eval set.
3. Unanswerable-query pass rate = 100%.
4. Injection fixture passes.
5. Latency and token numbers recorded, not guessed.

## 4. Fixture repositories (planned)

| Fixture | Purpose |
|---------|---------|
| `fixtures/simple_api` (Python/FastAPI) | routes, models, service layer, known call chain |
| `fixtures/ts_app` (TypeScript/Express) | imports, classes, auth flow, common dynamic patterns |
| `fixtures/mixed_repo` (multi-language) | language detection, Markdown/YAML/JSON chunking, binaries/generated files to filter |

Each fixture is small, committed with a fixed commit SHA reference, and has a hand-written ground-truth map of chunks/symbols/relationships.

## 5. Commands

Available now (M1):

```bash
.venv/Scripts/python.exe -m pytest -q          # 41 unit/API tests, no external services
.venv/Scripts/python.exe -m ruff check .
.venv/Scripts/python.exe -m mypy apps/api/devknowledge
$env:PYTHONPATH="apps/api"; .venv/Scripts/python.exe -m alembic upgrade head --sql
cd apps/web && npm run typecheck && npm run lint && npm run build
```

Planned in later milestones:

```bash
docker compose -f infra/docker/compose.test.yml up --abort-on-container-exit
python -m devknowledge.eval.run --strategy hybrid_rerank --dataset v1
```

## 6. Known unverified areas

- Hosted LLM/embedding/rerank quality (no credentials yet).
- Real GitHub OAuth and webhook delivery (no credentials/secret yet).
- ANN recall and latency at production scale (no large repository indexed yet).
- Impact of pgvector post-filtering with many tenants (to measure in M4).

These are explicitly unresolved; no result will be claimed for them.
