"""Worker foundation checks. Jobs are deliberately absent until M3."""

from __future__ import annotations

from devknowledge.config import Settings
from devknowledge.worker.settings import WorkerSettings, build_redis_settings


def test_m1_registers_no_background_jobs() -> None:
    assert WorkerSettings.functions == []
    assert WorkerSettings.max_tries >= 2


def test_redis_settings_parse_database_from_dsn() -> None:
    settings = build_redis_settings(Settings(redis_url="redis://localhost:6379/2"))
    assert settings.host == "localhost"
    assert settings.database == 2
