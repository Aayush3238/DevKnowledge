"""Worker foundation and job registration checks."""

from __future__ import annotations

from devknowledge.config import Settings
from devknowledge.worker.jobs import full_index_job
from devknowledge.worker.settings import WorkerSettings, build_redis_settings


def test_full_index_job_is_registered() -> None:
    assert full_index_job in WorkerSettings.functions
    assert WorkerSettings.max_tries >= 2


def test_redis_settings_parse_database_from_dsn() -> None:
    settings = build_redis_settings(Settings(redis_url="redis://localhost:6379/2"))
    assert settings.host == "localhost"
    assert settings.database == 2
