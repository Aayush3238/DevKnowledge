"""Authentication API tests against an in-memory database."""

from __future__ import annotations

from httpx import AsyncClient

from devknowledge.security.passwords import hash_password, verify_password

from .conftest import csrf_headers

PASSWORD = "CorrectHorseBatteryStaple1!"


async def _register(client: AsyncClient, email: str = "dev@example.com", name: str = "Dev User"):
    headers = await csrf_headers(client)
    return await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PASSWORD, "display_name": name},
        headers=headers,
    )


async def test_register_creates_user_workspace_and_session(api_client: AsyncClient) -> None:
    response = await _register(api_client)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["email"] == "dev@example.com"
    assert "password" not in body and "token" not in body
    cookie = response.cookies.get("dk_session")
    assert cookie
    assert "httponly" in response.headers.get("set-cookie", "").lower()


async def test_me_requires_session(api_client: AsyncClient) -> None:
    assert (await api_client.get("/api/v1/auth/me")).status_code == 401
    assert (await _register(api_client)).status_code == 201
    me = await api_client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == "dev@example.com"


async def test_duplicate_email_is_rejected(api_client: AsyncClient) -> None:
    assert (await _register(api_client)).status_code == 201
    api_client.cookies.clear()
    response = await _register(api_client, "DEV@example.com")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EMAIL_ALREADY_USED"


async def test_login_rejects_wrong_password(api_client: AsyncClient) -> None:
    assert (await _register(api_client)).status_code == 201
    api_client.cookies.clear()
    headers = await csrf_headers(api_client)
    response = await api_client.post(
        "/api/v1/auth/login",
        json={"email": "dev@example.com", "password": "wrong-password"},
        headers=headers,
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"


async def test_logout_revokes_session(api_client: AsyncClient) -> None:
    assert (await _register(api_client)).status_code == 201
    headers = await csrf_headers(api_client)
    response = await api_client.post("/api/v1/auth/logout", headers=headers)
    assert response.status_code == 204
    assert (await api_client.get("/api/v1/auth/me")).status_code == 401


async def test_state_changing_routes_require_csrf(api_client: AsyncClient) -> None:
    response = await api_client.post(
        "/api/v1/auth/register",
        json={"email": "x@example.com", "password": PASSWORD, "display_name": "X"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_FAILED"


def test_password_hashing_uses_argon2_and_verifies() -> None:
    hashed = hash_password(PASSWORD)
    assert hashed.startswith("$argon2id$")
    assert hashed != PASSWORD
    assert verify_password(hashed, PASSWORD)
    assert not verify_password(hashed, "another-password")
