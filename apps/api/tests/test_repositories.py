"""Repository connection API tests (public repos only, role enforcement)."""

from __future__ import annotations

import uuid

import httpx
import pytest
from httpx import AsyncClient

from devknowledge.config import Settings
from devknowledge.github.client import GitHubClient
from devknowledge.github.dependencies import GitHubCredential, github_credential
from devknowledge.repositories import routes as repository_routes

from .conftest import csrf_headers
from .test_auth import _register
from .test_github import PUBLIC_REPO
from .test_workspaces import _create_workspace


def _stub_client(private_only: bool = False) -> GitHubClient:
    def handler(_request: httpx.Request) -> httpx.Response:
        repo = {**PUBLIC_REPO, "private": True} if private_only else PUBLIC_REPO
        return httpx.Response(200, json=[repo])

    settings = Settings(environment="test", encryption_key="xLOPCkmcenbohHnItl4M5pQsBgyWUiGRCAJA1PrTG-8=")
    return GitHubClient(settings, httpx.AsyncClient(transport=httpx.MockTransport(handler)))


async def _prepare(app, api_client: AsyncClient, monkeypatch: pytest.MonkeyPatch, private_only: bool = False) -> str:
    app.dependency_overrides[github_credential] = lambda: GitHubCredential(token="stub-token", account_id=uuid.uuid4())
    monkeypatch.setattr(
        repository_routes,
        "GitHubClient",
        lambda _settings, _client: _stub_client(private_only),
    )
    await _register(api_client, "owner@example.com")
    return await _create_workspace(api_client)


async def test_connect_public_repository(api_client: AsyncClient, app, monkeypatch: pytest.MonkeyPatch) -> None:
    workspace_id = await _prepare(app, api_client, monkeypatch)
    headers = await csrf_headers(api_client)
    response = await api_client.post(
        f"/api/v1/workspaces/{workspace_id}/repositories",
        json={"github_repo_id": 101},
        headers=headers,
    )
    assert response.status_code == 202, response.text
    body = response.json()
    assert body["repository"]["full_name"] == "octo/demo"
    assert body["repository"]["status"] == "connected"
    assert body["repository"]["is_private"] is False
    assert body["job_id"]


async def test_private_repository_is_rejected(api_client: AsyncClient, app, monkeypatch: pytest.MonkeyPatch) -> None:
    workspace_id = await _prepare(app, api_client, monkeypatch, private_only=True)
    headers = await csrf_headers(api_client)
    response = await api_client.post(
        f"/api/v1/workspaces/{workspace_id}/repositories",
        json={"github_repo_id": 101},
        headers=headers,
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PRIVATE_REPO_NOT_SUPPORTED"


async def test_duplicate_connection_and_disconnect(
    api_client: AsyncClient, app, monkeypatch: pytest.MonkeyPatch
) -> None:
    workspace_id = await _prepare(app, api_client, monkeypatch)
    headers = await csrf_headers(api_client)
    url = f"/api/v1/workspaces/{workspace_id}/repositories"

    first = await api_client.post(url, json={"github_repo_id": 101}, headers=headers)
    assert first.status_code == 202
    repo_id = first.json()["repository"]["id"]

    second = await api_client.post(url, json={"github_repo_id": 101}, headers=headers)
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "REPOSITORY_ALREADY_CONNECTED"

    listing = await api_client.get(url)
    assert len(listing.json()) == 1

    deleted = await api_client.delete(
        f"/api/v1/repositories/{repo_id}?workspace_id={workspace_id}",
        headers=await csrf_headers(api_client),
    )
    assert deleted.status_code == 204
    assert (await api_client.get(url)).json() == []
