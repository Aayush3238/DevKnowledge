"""Readiness checks. Each check is independently testable with a fake dependency."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker


@dataclass(frozen=True)
class CheckResult:
    name: str
    ok: bool
    detail: str

    def as_dict(self) -> dict[str, str | bool]:
        return {"ok": self.ok, "detail": self.detail}


async def check_database(sessionmaker: async_sessionmaker[AsyncSession]) -> CheckResult:
    try:
        async with sessionmaker() as session:
            await session.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001 - readiness must report, not raise
        return CheckResult("database", False, f"unavailable: {type(exc).__name__}")
    return CheckResult("database", True, "ok")


async def check_redis(client: object) -> CheckResult:
    ping = getattr(client, "ping", None)
    if ping is None:
        return CheckResult("redis", False, "client does not support ping")
    try:
        result = ping()
        if hasattr(result, "__await__"):
            result = await result
    except Exception as exc:  # noqa: BLE001
        return CheckResult("redis", False, f"unavailable: {type(exc).__name__}")
    if result is not True:
        return CheckResult("redis", False, "unexpected ping response")
    return CheckResult("redis", True, "ok")


async def check_migrations(sessionmaker: async_sessionmaker[AsyncSession]) -> CheckResult:
    try:
        async with sessionmaker() as session:
            exists = await session.execute(text("SELECT to_regclass('public.alembic_version')"))
            if exists.scalar_one_or_none() is None:
                return CheckResult("migrations", False, "alembic_version table missing")
            rows = await session.execute(text("SELECT version_num FROM alembic_version"))
            revisions: Sequence[str] = rows.scalars().all()
    except Exception as exc:  # noqa: BLE001
        return CheckResult("migrations", False, f"unavailable: {type(exc).__name__}")
    if not revisions:
        return CheckResult("migrations", False, "no revision applied")
    return CheckResult("migrations", True, ", ".join(revisions))


async def run_readiness_checks(
    sessionmaker: async_sessionmaker[AsyncSession], redis: object
) -> list[CheckResult]:
    return [
        await check_database(sessionmaker),
        await check_redis(redis),
        await check_migrations(sessionmaker),
    ]
