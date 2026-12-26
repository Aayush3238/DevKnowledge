"""Configuration guards: secrets and driver choices fail fast."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from devknowledge.config import Settings, get_settings


def test_local_defaults_are_valid() -> None:
    settings = Settings(environment="local")
    assert settings.api_v1_prefix == "/api/v1"
    assert settings.embedding_dimension == 768
    assert settings.llm_provider == "ollama"


def test_production_requires_core_secrets() -> None:
    with pytest.raises(ValidationError, match="Missing required production settings"):
        Settings(environment="production")


def test_production_allows_optional_github_integrations_to_be_unset() -> None:
    settings = Settings(
        environment="production",
        session_secret="s",
        csrf_secret="c",
        encryption_key="xLOPCkmcenbohHnItl4M5pQsBgyWUiGRCAJA1PrTG-8=",
    )
    assert settings.github_client_id == ""


def test_production_rejects_debug() -> None:
    with pytest.raises(ValidationError, match="DEBUG must be false"):
        Settings(
            environment="production",
            debug=True,
            session_secret="s",
            csrf_secret="c",
            encryption_key="xLOPCkmcenbohHnItl4M5pQsBgyWUiGRCAJA1PrTG-8=",
            github_client_id="id",
            github_client_secret="secret",
            github_webhook_secret="webhook",
        )


def test_managed_postgres_urls_are_normalized_to_asyncpg() -> None:
    settings = Settings(database_url="postgresql://user:pass@render-host:5432/devknowledge")
    assert settings.database_url == "postgresql+asyncpg://user:pass@render-host:5432/devknowledge"


def test_database_url_must_be_async() -> None:
    with pytest.raises(ValidationError, match="postgresql\\+asyncpg"):
        Settings(database_url="mysql://localhost/devknowledge")


def test_settings_are_cached(monkeypatch: pytest.MonkeyPatch) -> None:
    get_settings.cache_clear()
    monkeypatch.setenv("APP_VERSION", "9.9.9")
    first = get_settings()
    second = get_settings()
    assert first is second
    assert first.app_version == "9.9.9"
    get_settings.cache_clear()
