"""Application configuration. All secrets come from the environment, never from code."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from cryptography.fernet import Fernet
from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    environment: Literal["local", "test", "production"] = "local"
    debug: bool = False
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"
    app_version: str = "0.1.0"

    database_url: str = "postgresql+asyncpg://devknowledge:devknowledge@localhost:5432/devknowledge"
    database_echo: bool = False
    redis_url: str = "redis://localhost:6379/0"

    session_secret: str = ""
    csrf_secret: str = ""
    encryption_key: str = ""
    session_ttl_seconds: int = Field(default=7 * 24 * 3600, ge=60)
    session_cookie_name: str = "dk_session"
    csrf_cookie_name: str = "dk_csrf"
    csrf_header_name: str = "X-CSRF-Token"

    github_client_id: str = ""
    github_client_secret: str = ""
    github_webhook_secret: str = ""
    github_api_base_url: str = "https://api.github.com"
    github_oauth_base_url: str = "https://github.com/login/oauth"
    github_oauth_redirect_uri: str = "http://localhost:8000/api/v1/auth/github/callback"
    oauth_state_ttl_seconds: int = Field(default=600, ge=30)

    gemini_api_key: str = ""
    llm_provider: Literal["ollama", "gemini"] = "ollama"
    embedding_provider: Literal["ollama", "gemini"] = "ollama"
    rerank_provider: Literal["local"] = "local"
    ollama_base_url: str = "http://localhost:11434"
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_embedding_model: str = "gemini-embedding-001"
    embedding_dimension: int = Field(default=768, ge=1, le=4096)

    max_files_per_repo: int = Field(default=5000, ge=1)
    max_file_bytes: int = Field(default=1_048_576, ge=1)
    ingest_concurrency: int = Field(default=4, ge=1, le=32)
    embedding_batch_size: int = Field(default=8, ge=1)

    @field_validator("encryption_key")
    @classmethod
    def validate_encryption_key(cls, value: str) -> str:
        if value:
            try:
                Fernet(value.encode())
            except (ValueError, TypeError) as exc:
                raise ValueError("ENCRYPTION_KEY must be a valid base64 Fernet key") from exc
        return value

    @field_validator("database_url")
    @classmethod
    def require_async_driver(cls, value: str) -> str:
        # Managed providers (e.g. Render) supply postgresql:// URLs; normalize to asyncpg.
        if value.startswith(("postgresql://", "postgres://")):
            value = "postgresql+asyncpg://" + value.split("://", 1)[1]
        if not value.startswith("postgresql+asyncpg://"):
            raise ValueError("DATABASE_URL must use the postgresql+asyncpg:// scheme")
        return value

    @model_validator(mode="after")
    def enforce_production_secrets(self) -> Settings:
        if self.environment == "production":
            if self.debug:
                raise ValueError("DEBUG must be false in production")
            # Core security secrets are mandatory; GitHub OAuth/webhook credentials are
            # optional integrations that can be configured after first deploy.
            required = (
                "session_secret",
                "csrf_secret",
                "encryption_key",
            )
            missing = [name for name in required if not getattr(self, name)]
            if missing:
                raise ValueError(f"Missing required production settings: {', '.join(missing)}")
        return self

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
