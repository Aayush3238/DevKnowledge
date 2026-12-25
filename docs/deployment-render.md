# Deploying DevKnowledge on Render

This Blueprint deploys all five services: managed Postgres (pgvector), Redis-compatible Key Value, FastAPI, ARQ worker, and Next.js.

## 1. Prerequisites

- GitHub account with this repository: `https://github.com/Aayush3238/DevKnowledge.git`
- Render account (free signup; paid compute required because background workers have no free plan)
- Gemini API key from Google AI Studio

Generate a Fernet key locally for encrypted GitHub tokens:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

## 2. Launch the Blueprint

1. Render Dashboard → **New** → **Blueprint**
2. Connect `https://github.com/Aayush3238/DevKnowledge.git`, branch `main`
3. Render detects `render.yaml` and prompts for `sync: false` env vars. Fill in:
   - `ENCRYPTION_KEY`: Fernet key from step 1
   - `GEMINI_API_KEY`: your Gemini API key
   - `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`: from the OAuth App (step 3)
   - `GITHUB_WEBHOOK_SECRET`: a strong random string (step 4)
   - `GITHUB_OAUTH_REDIRECT_URI`: `https://devknowledge-web.onrender.com/api/v1/auth/github/callback`
4. Apply. First deploy installs dependencies, starts Postgres/Key Value, runs `alembic upgrade head`, and starts API + worker + web.

## 3. GitHub OAuth App

GitHub → Settings → Developer settings → OAuth Apps → **New OAuth App**:

| Field | Value |
|---|---|
| Application name | `DevKnowledge` |
| Homepage URL | `https://devknowledge-web.onrender.com` |
| Authorization callback URL | `https://devknowledge-web.onrender.com/api/v1/auth/github/callback` |

Copy `Client ID` and `Client Secret` into the Blueprint values above.

## 4. GitHub Webhook

For each repository you want auto-indexed (or at org level):

Settings → Webhooks → **Add webhook**:

| Field | Value |
|---|---|
| Payload URL | `https://devknowledge-web.onrender.com/webhooks/github` |
| Content type | `application/json` |
| Secret | the same value as `GITHUB_WEBHOOK_SECRET` |
| Events | Just the push event |

## 5. Why the web URL is the single public origin

`devknowledge-web` proxies these paths at **runtime** to `API_UPSTREAM` (`https://devknowledge-api.onrender.com`):

- `/api/*`
- `/health/*`
- `/webhooks/*`
- `/docs`, `/openapi.json`

Because the browser only ever talks to `devknowledge-web.onrender.com`, the session and CSRF cookies stay first-party — no CORS changes or `SameSite=None` required. Set `API_UPSTREAM` on the web service if you attach a custom domain later (the API URL stays the same).

## 6. Verify

| URL | Expected |
|---|---|
| `https://devknowledge-web.onrender.com/health/live` | `200 {"status":"ok"}` |
| `https://devknowledge-web.onrender.com/health/ready` | `200`, checks `database`, `redis`, `migrations` all `ok` |
| `https://devknowledge-web.onrender.com/docs` | OpenAPI UI |
| `https://devknowledge-web.onrender.com/auth` | Sign-in screen |

Then sign in with GitHub, connect a public repository, watch the indexing job complete, and test search/chat/architecture.

## 7. Notes and cost

- `alembic upgrade head` runs automatically on API start (`infra/docker/start-api.sh`), so schema migrations apply on each deploy.
- Render Postgres supports `pgvector`; migration `0001_initial_schema` creates the extension.
- Render Key Value is Redis-compatible; ARQ uses it for the indexing queue and webhook dedupe.
- Background workers have **no free plan** on Render; the Blueprint uses `0.5c-512mb` for API, worker, and web plus `0.1c-256mb` Postgres and `256mb` Key Value. Check current pricing in the Render dashboard before applying.
- Free-tier web services sleep after 15 minutes idle; the Blueprint uses paid `0.5c-512mb` so webhooks and indexing respond promptly.

## 8. Troubleshooting

- `/health/ready` returns 503 with a failing check → inspect API logs (`DATABASE_URL`, `REDIS_URL`, or migration failure).
- OAuth redirect mismatch → ensure GitHub callback URL matches `GITHUB_OAUTH_REDIRECT_URI` exactly.
- Webhook 401 → `GITHUB_WEBHOOK_SECRET` differs from the secret entered in GitHub.
- Indexing stuck in `queued` → worker logs; verify `REDIS_URL` and that `devknowledge-worker` deployed.
