"""GitHub REST client.

All outbound hosts are derived from settings (no user-supplied URLs), which is the
SSRF boundary. The client never logs tokens.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx

from devknowledge.config import Settings

from .errors import GitHubAuthError, GitHubError, GitHubRateLimited, GitHubRepositoryNotFound


@dataclass(frozen=True)
class GitHubIdentity:
    github_id: int
    login: str
    email: str | None
    name: str | None
    avatar_url: str | None


@dataclass(frozen=True)
class PRFile:
    path: str
    status: str
    patch: str


@dataclass(frozen=True)
class PullRequestDiff:
    number: int
    title: str
    base_sha: str
    head_sha: str
    files: list[PRFile]


@dataclass(frozen=True)
class CommitChange:
    added: list[str]
    modified: list[str]
    removed: list[str]
    status: str


@dataclass(frozen=True)
class GitHubRepository:
    github_id: int
    owner_login: str
    name: str
    full_name: str
    default_branch: str
    description: str | None
    html_url: str
    is_private: bool


class GitHubClient:
    def __init__(self, settings: Settings, http_client: httpx.AsyncClient | None = None) -> None:
        self._settings = settings
        self._client = http_client or httpx.AsyncClient(timeout=15.0)

    async def aclose(self) -> None:
        await self._client.aclose()

    def _headers(self, token: str | None = None) -> dict[str, str]:
        headers = {
            "Accept": "application/json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "DevKnowledge/0.1",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    async def _request(
        self,
        method: str,
        url: str,
        *,
        token: str | None = None,
        params: dict[str, Any] | None = None,
    ) -> httpx.Response:
        try:
            response = await self._client.request(method, url, headers=self._headers(token), params=params)
        except httpx.HTTPError as exc:
            raise GitHubError(message="GitHub is unreachable.") from exc

        remaining = response.headers.get("X-RateLimit-Remaining")
        if response.status_code in (403, 429) and remaining == "0":
            reset = response.headers.get("X-RateLimit-Reset", "")
            retry_after = 60
            if reset.isdigit():
                retry_after = max(1, int(reset) - int(datetime.now(UTC).timestamp()))
            raise GitHubRateLimited(retry_after)
        return response

    async def exchange_code(self, code: str) -> tuple[str, list[str]]:
        url = f"{self._settings.github_oauth_base_url}/access_token"
        response = await self._client.post(
            url,
            headers={"Accept": "application/json"},
            data={
                "client_id": self._settings.github_client_id,
                "client_secret": self._settings.github_client_secret,
                "code": code,
            },
        )
        if response.status_code != 200:
            raise GitHubAuthError()
        payload = response.json()
        token = payload.get("access_token")
        if not token:
            raise GitHubAuthError(message=payload.get("error_description") or "OAuth exchange failed.")
        return token, [part for part in str(payload.get("scope", "")).split(",") if part]

    async def get_identity(self, token: str) -> GitHubIdentity:
        response = await self._request("GET", f"{self._settings.github_api_base_url}/user", token=token)
        if response.status_code == 401:
            raise GitHubAuthError()
        if response.status_code != 200:
            raise GitHubError()
        data = response.json()
        return GitHubIdentity(
            github_id=int(data["id"]),
            login=data["login"],
            email=data.get("email"),
            name=data.get("name"),
            avatar_url=data.get("avatar_url"),
        )

    async def get_primary_email(self, token: str) -> str | None:
        if identity_email := (await self.get_identity(token)).email:
            return identity_email
        response = await self._request("GET", f"{self._settings.github_api_base_url}/user/emails", token=token)
        if response.status_code != 200:
            return None
        for entry in response.json():
            if entry.get("primary"):
                email = entry.get("email")
                return str(email) if email else None
        return None

    async def list_repositories(
        self, token: str, per_page: int = 100, *, include_private: bool = False
    ) -> list[GitHubRepository]:
        response = await self._request(
            "GET",
            f"{self._settings.github_api_base_url}/user/repos",
            token=token,
            params={"per_page": min(per_page, 100), "sort": "updated", "type": "owner"},
        )
        if response.status_code == 401:
            raise GitHubAuthError()
        if response.status_code != 200:
            raise GitHubError()
        # Public repositories only in v1 by default — enforced in the client, not just the UI.
        # include_private is used only server-side to distinguish "private" from "not found".
        return [self._parse_repo(item) for item in response.json() if include_private or not item.get("private")]

    async def get_repository(self, token: str, owner: str, repo: str) -> GitHubRepository:
        response = await self._request("GET", f"{self._settings.github_api_base_url}/repos/{owner}/{repo}", token=token)
        if response.status_code == 404:
            raise GitHubRepositoryNotFound()
        if response.status_code == 401:
            raise GitHubAuthError()
        if response.status_code != 200:
            raise GitHubError()
        return self._parse_repo(response.json())

    async def get_commit_sha(self, token: str, owner: str, repo: str, ref: str) -> str:
        response = await self._request(
            "GET",
            f"{self._settings.github_api_base_url}/repos/{owner}/{repo}/commits/{ref}",
            token=token,
        )
        if response.status_code != 200:
            raise GitHubError(message="Could not resolve the default branch commit.")
        sha = response.json().get("sha")
        if not isinstance(sha, str):
            raise GitHubError(message="GitHub returned an invalid commit SHA.")
        return sha

    async def get_pull_request_diff(self, token: str, owner: str, repo: str, number: int) -> PullRequestDiff:
        pr_response = await self._request(
            "GET",
            f"{self._settings.github_api_base_url}/repos/{owner}/{repo}/pulls/{number}",
            token=token,
        )
        if pr_response.status_code == 404:
            raise GitHubRepositoryNotFound(message=f"Pull request #{number} not found.")
        if pr_response.status_code != 200:
            raise GitHubError(message="Could not fetch pull request metadata.")
        pr = pr_response.json()
        files_response = await self._request(
            "GET",
            f"{self._settings.github_api_base_url}/repos/{owner}/{repo}/pulls/{number}/files",
            token=token,
            params={"per_page": 100},
        )
        if files_response.status_code != 200:
            raise GitHubError(message="Could not fetch pull request files.")
        files = [
            PRFile(
                path=str(item.get("filename", "")),
                status=str(item.get("status", "modified")),
                patch=str(item.get("patch", "")),
            )
            for item in files_response.json()
            if item.get("filename")
        ]
        return PullRequestDiff(
            number=number,
            title=str(pr.get("title", "")),
            base_sha=str(pr.get("base", {}).get("sha", "")),
            head_sha=str(pr.get("head", {}).get("sha", "")),
            files=files,
        )

    async def compare(self, token: str, owner: str, repo: str, base: str, head: str) -> CommitChange:
        response = await self._request(
            "GET",
            f"{self._settings.github_api_base_url}/repos/{owner}/{repo}/compare/{base}...{head}",
            token=token,
        )
        if response.status_code == 404:
            raise GitHubRepositoryNotFound()
        if response.status_code != 200:
            raise GitHubError(message="Could not compare commits.")
        payload = response.json()
        change = CommitChange(added=[], modified=[], removed=[], status=str(payload.get("status", "")))
        for item in payload.get("files", []):
            filename = str(item.get("filename", ""))
            if not filename:
                continue
            if item.get("status") == "added":
                change.added.append(filename)
            elif item.get("status") == "removed":
                change.removed.append(filename)
            else:
                change.modified.append(filename)
        return change

    @staticmethod
    def _parse_repo(data: dict[str, Any]) -> GitHubRepository:
        return GitHubRepository(
            github_id=int(data["id"]),
            owner_login=data["owner"]["login"],
            name=data["name"],
            full_name=data["full_name"],
            default_branch=data.get("default_branch") or "main",
            description=data.get("description"),
            html_url=data["html_url"],
            is_private=bool(data.get("private")),
        )
