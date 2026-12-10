# DevKnowledge — API Design (M0)

**Status:** Design contract. No endpoints are implemented yet. FastAPI will generate OpenAPI from Pydantic models; the frontend client types are generated from that schema.

---

## 1. Conventions

- Base path: `/api/v1`. Health and webhook endpoints are unversioned exceptions: `/health/*`, `/webhooks/github`.
- JSON only. `Content-Type: application/json`; streaming uses `text/event-stream`.
- Authentication: opaque session cookie `dk_session` (`HttpOnly; Secure; SameSite=Lax`, path `/`). State-changing endpoints require an `X-CSRF-Token` header matching a cookie-backed token.
- Authorization: every repository-scoped route resolves a `RepositoryContext(user, workspace, repository, role)` in a dependency. Services never trust a raw `repository_id` from the request body.
- Pagination: `?page=1&per_page=20` (max 100) → `{items, page, per_page, total}`.
- Idempotency: `POST` routes that create jobs accept `Idempotency-Key`; replay returns the original job.
- Request correlation: `X-Request-ID` echoed in responses and included in all logs.
- Versioning: path-based v1; breaking changes introduce v2. Additive fields are non-breaking.

### Error envelope

```json
{
  "error": {
    "code": "REPOSITORY_NOT_FOUND",
    "message": "Repository does not exist or is not accessible to this user.",
    "request_id": "01J8...",
    "details": {}
  }
}
```

| Status | Meaning |
|--------|---------|
| 400 `VALIDATION_ERROR` | Malformed input; `details.field_errors` |
| 401 `UNAUTHENTICATED` | Missing/expired session |
| 403 `FORBIDDEN` | Authenticated but lacks workspace role |
| 404 `REPOSITORY_NOT_FOUND` | Also used to avoid leaking existence of another tenant's repo |
| 409 `CONFLICT` | Duplicate repository/slug, stale webhook state |
| 409 `PRIVATE_REPO_NOT_SUPPORTED` | Selected GitHub repo is private; public repos only in v1 |
| 422 `UNPROCESSABLE_STATE` | Repository not indexed, job in wrong state |
| 429 `RATE_LIMITED` | Include `Retry-After` |
| 500 `INTERNAL` | Never include stack traces or secrets |

### Rate limits (planned, Redis-backed)
Auth endpoints 10/min/IP; search/chat 60/min/user; ingest/refresh 10/hour/user; GitHub proxy 300/hour/user. Outbound GitHub calls use a separate shared budget with backoff.

---

## 2. Auth

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/auth/register` | `{email, password, display_name}` → 201 user; sets session cookie |
| POST | `/auth/login` | `{email, password}` → 200 user; rotates session |
| POST | `/auth/logout` | Revokes session; clears cookie |
| GET | `/auth/me` | Current user + memberships |
| GET | `/auth/csrf` | Bootstrap double-submit CSRF cookie; returns `{csrf_token}` |
| GET | `/auth/github/start` | 302 to GitHub with `state` stored in Redis (10 min TTL) |
| GET | `/auth/github/callback?code&state` | Validates state, exchanges code server-side, creates/links account, sets cookie, 302 to app |
| POST | `/auth/password/change` | `{current_password, new_password}` |

GitHub access tokens are **never** serialized in any response. `/auth/me` exposes `{id, email, display_name, avatar_url, has_github_connection: true}` only.

---

## 3. Workspaces and members

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/workspaces` | Workspaces the user belongs to |
| POST | `/workspaces` | `{name, slug}` → 201 |
| GET | `/workspaces/{workspace_id}` | Detail + stats |
| PATCH | `/workspaces/{workspace_id}` | `{name}` (owner/admin) |
| GET | `/workspaces/{workspace_id}/members` | Members with roles |
| POST | `/workspaces/{workspace_id}/members` | `{email, role}` invite/add |
| PATCH | `/workspaces/{workspace_id}/members/{user_id}` | `{role}` |
| DELETE | `/workspaces/{workspace_id}/members/{user_id}` | Remove member |

Roles: owner > admin > member > viewer. Connect/refresh repo: admin+. Chat/search: member+. Settings member changes: owner only.

---

## 4. GitHub integration and repositories

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/github/repositories?page&per_page&q` | Proxy GitHub list for the connected account; cached, rate-limit aware |
| GET | `/github/repositories/{owner}/{repo}` | Metadata + default branch SHA |
| GET | `/workspaces/{workspace_id}/repositories` | Connected repos with status/stats |
| POST | `/workspaces/{workspace_id}/repositories` | `{github_repo_id}` → 201 `{repository}` in M2; M3 adds the 202 `{job_id}` and full-index enqueue |
| GET | `/repositories/{repo_id}` | Detail: status, SHA, counts, last indexed |
| PATCH | `/repositories/{repo_id}` | `{display_name?, auto_index?}` |
| POST | `/repositories/{repo_id}/refresh` | Full re-index → 202 job |
| DELETE | `/repositories/{repo_id}` | Disconnect: soft-delete repo, purge derived data in background |
| GET | `/repositories/{repo_id}/files?path&page&per_page` | Indexed file list + indexable flag/skip reason |
| GET | `/repositories/{repo_id}/files/{file_id}?start_line&end_line` | File content slice for code view |

`GET /github/repositories` never returns tokens and never accepts a URL parameter — host allowlist prevents SSRF. It filters out private repos in v1; if a private `github_repo_id` is submitted to `POST /workspaces/{id}/repositories`, the API returns `409 PRIVATE_REPO_NOT_SUPPORTED` without creating any rows.

---

## 5. Indexing and progress

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/repositories/{repo_id}/indexing/jobs?page&per_page` | Job history |
| GET | `/repositories/{repo_id}/indexing/jobs/{job_id}` | Job detail: stage, counters, error |
| POST | `/repositories/{repo_id}/indexing/jobs/{job_id}/retry` | Retry failed/dead-letter job |
| GET | `/repositories/{repo_id}/indexing/events` | **SSE** progress stream |

SSE event format:

```
event: progress
data: {"job_id":"...","stage":"parse","files_done":120,"files_total":430,"chunks_written":980}

event: completed
data: {"job_id":"...","status":"succeeded","chunks_written":3120}

event: failed
data: {"error":{"code":"INDEXING_FAILED","message":"..."}}
```

SSE is chosen over WebSockets because progress is unidirectional; the client reconnects with `Last-Event-ID` and the server replays from Redis-backed job state.

---

## 6. Search and code inspection

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/repositories/{repo_id}/search` | Multi-strategy retrieval |
| GET | `/repositories/{repo_id}/symbols?q&kind&path&page` | Symbol lookup |
| GET | `/repositories/{repo_id}/symbols/{symbol_id}/references` | Inbound relationships |
| GET | `/repositories/{repo_id}/routes?method&q` | Discovered API endpoints |
| POST | `/repositories/{repo_id}/search/similar` | `{chunk_id, top_k}` related chunks |

Search request/response:

```json
// POST /repositories/{id}/search
{
  "query": "where is the database connection initialized",
  "mode": "hybrid",              // semantic | keyword | hybrid
  "top_k": 8,
  "rerank": true,
  "include_context_lines": 3,
  "path_filter": ["src/db/**"]
}
```

```json
{
  "results": [
    {
      "chunk_id": "...",
      "file_id": "...",
      "path": "src/db/connection.ts",
      "language": "typescript",
      "symbol_name": "createConnection",
      "symbol_type": "function",
      "start_line": 12, "end_line": 48,
      "snippet": "...",
      "scores": {"keyword_rank": 3, "vector_similarity": 0.81, "rrf": 0.032, "rerank": 0.94},
      "context": {"before": "...", "after": "..."}
    }
  ],
  "trace_id": "...",
  "latency_ms": 142,
  "token_count": 2140
}
```

Scores are always returned so retrieval is explainable and measurable. `path_filter` is validated against the repository's known file set; arbitrary filesystem paths are rejected.

---

## 7. Conversations and AI answers

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/repositories/{repo_id}/conversations` | `{title?}` → conversation |
| GET | `/repositories/{repo_id}/conversations?page` | Recent conversations |
| GET | `/conversations/{conv_id}?page` | Message history (paginated) |
| PATCH | `/conversations/{conv_id}` | `{title?, archived?}` |
| DELETE | `/conversations/{conv_id}` | Delete |
| POST | `/conversations/{conv_id}/messages` | **SSE** answer stream |
| POST | `/conversations/{conv_id}/messages/sync` | Non-streaming; used by tests/eval |

Message request: `{content, mode: "rag"|"investigate", options: {top_k, include_tool_trace}}`.

SSE events:

```
event: status   data: {"phase":"retrieving"}
event: sources  data: {"citations":[{"chunk_id":"...","path":"...","start_line":12,"end_line":48,"quote":"..."}]}
event: delta    data: {"text":"The connection is created in "}
event: answer   data: {"claims":[{"kind":"source","text":"...","citations":[0]},{"kind":"inference","text":"...","citations":[]},{"kind":"unknown","text":"Not verifiable from indexed code."}]}
event: trace    data: {"retrieval":[{"chunk_id":"...","keyword_rank":...,"vector_similarity":...,"rerank":...}],"tokens":{...}}
event: done     data: {"message_id":"..."}
event: error    data: {"error":{"code":"GENERATION_FAILED","message":"..."}}
```

Answer contract rules:
- `kind: source` must have at least one valid citation; `inference` must be phrased as inference; `unknown` must be used when context is insufficient.
- Every citation is checked against chunks actually present in the context before the message is persisted. Invalid citations cause the claim to be downgraded to `unknown`, never emitted as sourced.
- If retrieval returns nothing relevant, the response is an explicit "cannot verify from indexed source" message, not a general-knowledge answer.

---

## 8. Architecture intelligence

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/repositories/{repo_id}/architecture/overview` | Languages, module counts, key files, stats |
| GET | `/repositories/{repo_id}/architecture/tree` | Directory/module tree with symbol counts |
| GET | `/repositories/{repo_id}/architecture/graph?root&depth&types` | Nodes + edges for React Flow |
| GET | `/repositories/{repo_id}/architecture/flows?symbol_id&direction` | Call chain / execution path |
| GET | `/repositories/{repo_id}/architecture/impact?symbol_id&depth` | Impact analysis with affected files |
| GET | `/repositories/{repo_id}/architecture/modules/{module_id}` | Module detail + symbols + edges |

Graph response shape:

```json
{
  "nodes": [{"id":"file:src/auth.ts","type":"file","label":"auth.ts","path":"src/auth.ts","metrics":{"symbols":12}}],
  "edges": [{"id":"...","source":"file:src/auth.ts","target":"file:src/db.ts","type":"imports","confidence":0.95}],
  "truncated": false
}
```

Depth and node count are capped; `truncated: true` tells the UI to offer "expand".

---

## 9. Developer intelligence tools

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/repositories/{repo_id}/tools/explain` | `{symbol_id? or query}` → grounded explanation |
| POST | `/repositories/{repo_id}/tools/trace-flow` | `{symbol_id, max_depth}` → execution flow |
| POST | `/repositories/{repo_id}/tools/impact` | `{symbol_id, max_depth}` → impact report |
| POST | `/repositories/{repo_id}/tools/summarize` | `{}` → architecture summary |
| POST | `/repositories/{repo_id}/tools/find-endpoints` | `{query?}` → endpoint list |
| POST | `/repositories/{repo_id}/investigations` | **SSE** agent workflow with step events |

Investigation SSE adds:

```
event: step    data: {"n":1,"tool":"search_code","input":{"query":"login route"},"result_count":5}
event: step    data: {"n":2,"tool":"read_file","input":{"path":"src/auth.ts","lines":[20,90]}}
event: answer  data: {"steps taken":..., "claims":[...], "unresolved":[...]}
```

Agent constraints enforced server-side: max 6 steps, max 12 tool calls, 30s budget, read-only tools, path allowlist, 8 KB output cap per tool call. On limit/error, server emits `event: fallback` and returns the standard RAG answer.

---

## 10. Webhooks

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/webhooks/github` | Push events only |

- Requires `X-GitHub-Event: push`, `X-GitHub-Delivery`, `X-Hub-Signature-256`.
- Signature verified over raw request bytes with HMAC-SHA256 and `compare_digest`; invalid → 401 with no job enqueued.
- Unknown event types → 200 `{ignored: true}` (prevents GitHub retries).
- Duplicate delivery → 200 `{duplicate: true}`.
- Stale commit (not descendant of indexed SHA) → 200 `{ignored: "stale"}` with audit log.
- Accepted → 202 `{job_id}`.

No session auth on this route; the HMAC signature is the credential.

---

## 11. Eval and health

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/health/live` | Process alive; no dependencies |
| GET | `/health/ready` | DB, Redis, migration version, queue connectivity |
| GET | `/eval/queries?dataset` | List eval questions |
| POST | `/eval/runs` | `{strategy, config}` → run id; executes reproducibly |
| GET | `/eval/runs/{id}` | Metrics per query and aggregate |
| GET | `/eval/runs?compare=true` | Compare keyword / vector / hybrid / hybrid+rerank |

Eval routes are available only when `ENABLE_EVAL_ENDPOINTS=true` (disabled in production by default).

---

## 12. Frontend contract notes

- All data fetching goes through `lib/api-client.ts`, generated from OpenAPI; no hand-written fetch URLs in components.
- React Query keys: `['repos']`, `['repo', id]`, `['search', id, queryHash]`, `['conversation', id]`, `['graph', id, paramsHash]`.
- SSE is consumed with `EventSource` for progress and streaming answers; `fetch` + readable stream is used where headers (CSRF) are required.
- Next.js dev rewrites `/api/:path*` → `http://api:8000/api/:path*` so cookies remain same-origin in the browser.
