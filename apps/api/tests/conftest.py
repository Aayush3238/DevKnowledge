"""Shared test fixtures.

M1 health tests need no external services. M2 domain tests use an in-memory SQLite
database through the same async SQLAlchemy models, plus a fake Redis for OAuth state.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from devknowledge.config import Settings
from devknowledge.db.base import Base
from devknowledge.main import create_app
from devknowledge.models import chat as chat_models  # noqa: F401 - register tables with Base.metadata
from devknowledge.models import code as code_models  # noqa: F401
from devknowledge.models import eval as eval_models  # noqa: F401
from devknowledge.models import identity as identity_models  # noqa: F401
from devknowledge.shared.dependencies import get_redis, get_session


@pytest.fixture
def settings() -> Settings:
    return Settings(
        environment="test",
        debug=False,
        database_url="postgresql+asyncpg://user:pass@localhost:5432/test_db",
        redis_url="redis://localhost:6379/1",
        session_secret="test-session-secret",
        csrf_secret="test-csrf-secret",
        # Test-only Fernet key; never reused outside tests.
        encryption_key="xLOPCkmcenbohHnItl4M5pQsBgyWUiGRCAJA1PrTG-8=",
        github_oauth_redirect_uri="http://test/api/v1/auth/github/callback",
        github_webhook_secret="test-webhook-secret",
    )


@pytest.fixture
def app(settings: Settings):
    return create_app(settings)


@pytest.fixture
def client(app):
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


class FakePipeline:
    def __init__(self, store: dict[str, str]) -> None:
        self.store = store
        self.operations: list[tuple[str, str]] = []

    def get(self, key: str) -> FakePipeline:
        self.operations.append(("get", key))
        return self

    def delete(self, key: str) -> FakePipeline:
        self.operations.append(("delete", key))
        return self

    async def execute(self) -> list[str | None]:
        results: list[str | None] = []
        for operation, key in self.operations:
            if operation == "get":
                results.append(self.store.get(key))
            else:
                self.store.pop(key, None)
        return results


class FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}

    async def ping(self) -> bool:
        return True

    async def close(self) -> None:
        return None

    async def set(self, key: str, value: str, ex: int | None = None) -> None:
        self.store[key] = value

    async def exists(self, key: str) -> int:
        return int(key in self.store)

    async def incr(self, key: str) -> int:
        value = int(self.store.get(key, 0)) + 1
        self.store[key] = str(value)
        return value

    async def expire(self, key: str, seconds: int) -> None:
        if key not in self.store:
            return
        self.store[f"ttl:{key}"] = str(seconds)

    async def ttl(self, key: str) -> int:
        return int(self.store.get(f"ttl:{key}", 0))

    async def get(self, key: str) -> str | None:
        return self.store.get(key)

    async def delete(self, key: str) -> None:
        self.store.pop(key, None)

    async def enqueue_job(self, name: str, *args) -> object:
        class Enqueued:
            job_id = f"fake-{name}-{len(self.store)}"

        return Enqueued()

    def pipeline(self) -> FakePipeline:
        return FakePipeline(self.store)


@pytest.fixture
def fake_redis() -> FakeRedis:
    return FakeRedis()


@pytest.fixture
async def db_sessionmaker():
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        yield factory
    finally:
        await engine.dispose()


@pytest.fixture
async def api_client(app, db_sessionmaker, fake_redis: FakeRedis) -> AsyncIterator[AsyncClient]:
    async def override_session():
        async with db_sessionmaker() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_redis] = lambda: fake_redis
    app.state.arq_redis = fake_redis
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as test_client,
    ):
        yield test_client
    app.dependency_overrides.clear()


async def csrf_headers(client: AsyncClient) -> dict[str, str]:
    """Fetch the double-submit CSRF cookie and return the matching header."""
    response = await client.get("/api/v1/auth/csrf")
    assert response.status_code == 200
    return {"X-CSRF-Token": response.json()["csrf_token"]}
