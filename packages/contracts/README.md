# Shared contracts

This package will hold TypeScript types generated from the FastAPI OpenAPI schema.

**Status (M1):** not generated yet. Generation is wired in M2 when the first domain
endpoints (auth, workspaces, repositories) exist. Until then, the web app contains no
hand-written API client — no UI feature depends on a contract that does not yet exist.

Planned command:

```bash
npm run generate:api --workspace packages/contracts
```
