"""GitHub client and OAuth tests using a stubbed HTTP transport (no real credentials)."""

from __future__ import annotations

import httpx
import pytest
from sqlalchemy import select

from devknowledge.auth import github_oauth
from devknowledge.config import Settings
from devknowledge.github.client import GitHubClient
from devknowledge.github.errors import GitHubRateLimited
from devknowledge.models.identity import OAuthAccount
from devknowledge.security.crypto import build_cipher

from .conftest import FakeRedis

PUBLIC_REPO = {
    "id": 101,
    "owner": {"login": "octo"},
    "name": "demo",
    "full_name": "octo/demo",
    "default_branch": "main",
    "description": "Demo repo",
    "html_url": "https://github.com/octo/demo",
    "private": False,
}


def _handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path.endswith("/access_token"):
        return httpx.Response(
            200, json={"access_token": "ghp_test_token", "scope": "read:user,user:email"}
        )
    if path == "/user":
        return httpx.Response(
            200,
            json={
                "id": 4242,
                "login": "octo",
                "name": "Octo Dev",
                "email": None,
                "avatar_url": "https://example.com/a.png",
            },
        )
    if path == "/user/emails":
        return httpx.Response(200, json=[{"email": "octo@example.com", "primary": True}])
    if path == "/user/repos":
        private = {**PUBLIC_REPO, "id": 102, "private": True, "name": "secret"}
        return httpx.Response(200, json=[PUBLIC_REPO, private])
    if path == "/repos/octo/demo":
        return httpx.Response(200, json=PUBLIC_REPO)
    return httpx.Response(404, json={})


def _client(settings: Settings, handler=_handler) -> GitHubClient:
    return GitHubClient(settings, httpx.AsyncClient(transport=httpx.MockTransport(handler)))


async def test_repository_listing_excludes_private_repos(settings: Settings) -> None:
    client = _client(settings)
    try:
        repos = await client.list_repositories("token")
    finally:
        await client.aclose()
    assert [repo.github_id for repo in repos] == [101]
    assert repos[0].full_name == "octo/demo"


async def test_rate_limit_is_exposed_with_retry_after(settings: Settings) -> None:
    def limited(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, headers={"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "0"})

    client = _client(settings, limited)
    try:
        with pytest.raises(GitHubRateLimited) as error:
            await client.list_repositories("token")
    finally:
        await client.aclose()
    assert error.value.details["retry_after"] >= 1


async def test_oauth_callback_creates_user_with_encrypted_token(
    settings: Settings, db_sessionmaker, fake_redis: FakeRedis
) -> None:
    started = await github_oauth.start(fake_redis, settings)
    client = _client(settings)
    async with db_sessionmaker() as session:
        user, _raw = await github_oauth.handle_callback(
            session, fake_redis, settings, code="code", state=started.state, client=client
        )
        account = await session.scalar(select(OAuthAccount).where(OAuthAccount.user_id == user.id))
        assert account is not None
        assert build_cipher(settings).decrypt(account.access_token_enc) == "ghp_test_token"
        assert account.access_token_enc != b"ghp_test_token"
        assert user.github_id == 4242


async def test_oauth_state_is_single_use(
    settings: Settings, db_sessionmaker, fake_redis: FakeRedis
) -> None:
    started = await github_oauth.start(fake_redis, settings)
    client = _client(settings)
    async with db_sessionmaker() as session:
        await github_oauth.handle_callback(
            session, fake_redis, settings, code="code", state=started.state, client=client
        )
    with pytest.raises(Exception) as error:
        async with db_sessionmaker() as session:
            await github_oauth.handle_callback(
                session,
                fake_redis,
                settings,
                code="code",
                state=started.state,
                client=_client(settings),
            )
    assert error.value.__class__.__name__ == "InvalidOAuthState"
