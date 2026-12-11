"""Download a repository tarball from GitHub's codeload host (one request, no blob fan-out)."""

from __future__ import annotations

import httpx

from devknowledge.config import Settings
from devknowledge.github.errors import GitHubError, GitHubRateLimited


class RepositoryFetcher:
    def __init__(self, settings: Settings, http_client: httpx.AsyncClient | None = None) -> None:
        self._settings = settings
        self._client = http_client or httpx.AsyncClient(timeout=60.0, follow_redirects=True)

    async def aclose(self) -> None:
        await self._client.aclose()

    async def fetch(self, owner: str, repo: str, ref: str, *, max_bytes: int = 100_000_000) -> bytes:
        # Host is fixed to codeload.github.com; no user-supplied URL is ever fetched.
        url = f"https://codeload.github.com/{owner}/{repo}/tar.gz/{ref}"
        try:
            async with self._client.stream("GET", url) as response:
                if response.status_code in (403, 429) and response.headers.get("X-RateLimit-Remaining") == "0":
                    raise GitHubRateLimited(60)
                if response.status_code == 404:
                    raise GitHubError(message="Repository tarball is not available.")
                if response.status_code != 200:
                    raise GitHubError()
                chunks: list[bytes] = []
                total = 0
                async for chunk in response.aiter_bytes(64 * 1024):
                    total += len(chunk)
                    if total > max_bytes:
                        raise GitHubError(message="Repository archive exceeds the configured size limit.")
                    chunks.append(chunk)
                return b"".join(chunks)
        except httpx.HTTPError as exc:
            raise GitHubError(message="Repository download failed.") from exc
