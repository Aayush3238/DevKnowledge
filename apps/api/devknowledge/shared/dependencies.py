"""FastAPI dependencies that expose infrastructure held on app.state.

Keeping these as dependencies (rather than reading app.state inside routes) lets tests
override them with fakes without touching application code.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import cast

from arq.connections import ArqRedis
from fastapi import Request
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from devknowledge.config import Settings


def get_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def get_sessionmaker(request: Request) -> async_sessionmaker[AsyncSession]:
    return cast(async_sessionmaker[AsyncSession], request.app.state.sessionmaker)


def get_redis(request: Request) -> Redis:
    return cast(Redis, request.app.state.redis)


def get_arq_redis(request: Request) -> ArqRedis:
    return cast(ArqRedis, request.app.state.arq_redis)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    sessionmaker = get_sessionmaker(request)
    async with sessionmaker() as session:
        yield session
