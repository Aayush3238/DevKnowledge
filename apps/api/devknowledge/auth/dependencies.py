"""FastAPI auth dependencies."""

from __future__ import annotations

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from devknowledge.config import Settings
from devknowledge.models.identity import User
from devknowledge.shared.dependencies import get_session, get_settings

from .service import require_user


async def current_user(
    request: Request,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
) -> User:
    return await require_user(session, request.cookies.get(settings.session_cookie_name))
