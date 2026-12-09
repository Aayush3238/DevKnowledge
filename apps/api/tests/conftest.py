"""Shared test fixtures. No real database or Redis connection is needed in M1."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from devknowledge.config import Settings
from devknowledge.main import create_app


@pytest.fixture
def settings() -> Settings:
    return Settings(
        environment="test",
        debug=False,
        database_url="postgresql+asyncpg://user:pass@localhost:5432/test_db",
        redis_url="redis://localhost:6379/1",
        session_secret="test-session-secret",
        csrf_secret="test-csrf-secret",
        encryption_key="test-encryption-key",
    )


@pytest.fixture
def app(settings: Settings):
    return create_app(settings)


@pytest.fixture
def client(app):
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
