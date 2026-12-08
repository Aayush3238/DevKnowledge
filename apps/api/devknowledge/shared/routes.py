"""Health routes. Thin wrappers over readiness checks."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from devknowledge import __version__
from devknowledge.shared.dependencies import get_redis, get_sessionmaker, get_settings
from devknowledge.shared.health import CheckResult, run_readiness_checks

router = APIRouter(tags=["health"])


async def get_readiness_checks(
    sessionmaker: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
    redis: Redis = Depends(get_redis),
) -> list[CheckResult]:
    return await run_readiness_checks(sessionmaker, redis)


@router.get("/health/live")
async def live(request: Request) -> dict[str, Any]:
    settings = get_settings(request)
    return {
        "status": "ok",
        "service": "devknowledge-api",
        "version": __version__,
        "environment": settings.environment,
    }


@router.get("/health/ready")
async def ready(
    request: Request,
    checks: list[CheckResult] = Depends(get_readiness_checks),
) -> JSONResponse:
    body = {
        "status": "ready" if all(check.ok for check in checks) else "unavailable",
        "checks": {check.name: check.as_dict() for check in checks},
    }
    return JSONResponse(
        status_code=status.HTTP_200_OK if all(check.ok for check in checks) else 503,
        content=body,
    )
