"""Workspace CRUD, membership and authorization tests."""

from __future__ import annotations

from httpx import AsyncClient

from .conftest import csrf_headers
from .test_auth import PASSWORD, _register


async def _login(client: AsyncClient, email: str) -> None:
    client.cookies.clear()
    headers = await csrf_headers(client)
    response = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD}, headers=headers
    )
    assert response.status_code == 200, response.text


async def _create_workspace(client: AsyncClient, name: str = "Engineering") -> str:
    headers = await csrf_headers(client)
    response = await client.post(
        "/api/v1/workspaces", json={"name": name, "slug": name.lower()}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def test_owner_can_create_and_list_workspaces(api_client: AsyncClient) -> None:
    await _register(api_client)
    workspace_id = await _create_workspace(api_client)
    response = await api_client.get("/api/v1/workspaces")
    assert response.status_code == 200
    assert any(item["id"] == workspace_id and item["role"] == "owner" for item in response.json())


async def test_other_user_cannot_see_workspace(api_client: AsyncClient) -> None:
    await _register(api_client, "owner@example.com")
    workspace_id = await _create_workspace(api_client)
    await _register(api_client, "other@example.com")

    response = await api_client.get(f"/api/v1/workspaces/{workspace_id}")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "WORKSPACE_NOT_FOUND"


async def test_owner_can_add_member_and_member_can_view(api_client: AsyncClient) -> None:
    await _register(api_client, "owner@example.com")
    await _register(api_client, "member@example.com")
    await _login(api_client, "owner@example.com")
    workspace_id = await _create_workspace(api_client)

    headers = await csrf_headers(api_client)
    added = await api_client.post(
        f"/api/v1/workspaces/{workspace_id}/members",
        json={"email": "member@example.com", "role": "member"},
        headers=headers,
    )
    assert added.status_code == 201, added.text

    await _login(api_client, "member@example.com")
    response = await api_client.get(f"/api/v1/workspaces/{workspace_id}")
    assert response.status_code == 200
    assert response.json()["role"] == "member"


async def test_member_cannot_add_other_members(api_client: AsyncClient) -> None:
    await _register(api_client, "owner@example.com")
    await _register(api_client, "member@example.com")
    await _login(api_client, "owner@example.com")
    workspace_id = await _create_workspace(api_client)

    headers = await csrf_headers(api_client)
    await api_client.post(
        f"/api/v1/workspaces/{workspace_id}/members",
        json={"email": "member@example.com", "role": "member"},
        headers=headers,
    )
    await _login(api_client, "member@example.com")
    headers = await csrf_headers(api_client)
    response = await api_client.post(
        f"/api/v1/workspaces/{workspace_id}/members",
        json={"email": "owner@example.com", "role": "admin"},
        headers=headers,
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "INSUFFICIENT_ROLE"


async def test_viewer_cannot_rename_workspace(api_client: AsyncClient) -> None:
    await _register(api_client, "owner@example.com")
    await _register(api_client, "viewer@example.com")
    await _login(api_client, "owner@example.com")
    workspace_id = await _create_workspace(api_client)
    headers = await csrf_headers(api_client)
    await api_client.post(
        f"/api/v1/workspaces/{workspace_id}/members",
        json={"email": "viewer@example.com", "role": "viewer"},
        headers=headers,
    )
    await _login(api_client, "viewer@example.com")
    headers = await csrf_headers(api_client)
    response = await api_client.patch(
        f"/api/v1/workspaces/{workspace_id}",
        json={"name": "Renamed"},
        headers=headers,
    )
    assert response.status_code == 403
