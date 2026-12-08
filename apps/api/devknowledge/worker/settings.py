"""ARQ worker lifecycle. No jobs are registered until M3 (repository ingestion)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from arq import Worker
from arq.connections import RedisSettings

from devknowledge.config import Settings, get_settings
from devknowledge.db.session import build_engine, build_redis, build_sessionmaker
from devknowledge.shared.logging import configure_logging, get_logger
from devknowledge.worker.jobs import full_index_job, incremental_job

logger = get_logger(__name__)


def build_redis_settings(settings: Settings) -> RedisSettings:
    return RedisSettings.from_dsn(settings.redis_url)


async def on_startup(ctx: dict[str, Any]) -> None:
    settings = get_settings()
    configure_logging(settings)
    engine = build_engine(settings)
    ctx["settings"] = settings
    ctx["engine"] = engine
    ctx["sessionmaker"] = build_sessionmaker(engine)
    ctx["redis"] = build_redis(settings)
    logger.info("Worker started")


async def on_shutdown(ctx: dict[str, Any]) -> None:
    await ctx["redis"].aclose()
    await ctx["engine"].dispose()
    logger.info("Worker stopped")


class WorkerSettings:
    """ARQ registration. Jobs are added here as milestones land."""

    functions: list[Callable[..., Any]] = [full_index_job, incremental_job]
    on_startup = on_startup
    on_shutdown = on_shutdown
    redis_settings = build_redis_settings(get_settings())
    max_jobs = 20
    job_timeout = 900
    max_tries = 3
    retry_delay_backoff = 2
    retry_delay_cap = 60


def create_worker(settings: Settings) -> Worker:
    return Worker(
        functions=WorkerSettings.functions,
        on_startup=on_startup,
        on_shutdown=on_shutdown,
        redis_settings=build_redis_settings(settings),
        max_jobs=settings.ingest_concurrency * 5,
    )
