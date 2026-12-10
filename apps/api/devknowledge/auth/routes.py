"""Authentication routes: registration, login, logout, GitHub OAuth."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import JSONResponse, RedirectResponse
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from devknowledge.config import Settings
from devknowledge.models.identity import OAuthAccount, User
from devknowledge.security.tokens import new_csrf_token
from devknowledge.shared.dependencies import get_redis, get_session, get_settings

from . import github_oauth, service
from .cookies import clear_session_cookie, set_session_cookie
from .dependencies import current_user
from .schemas import LoginRequest, RegisterRequest, UserResponse

router = APIRouter(prefix="/auth", tags=["auth"])


def _user_response(user: User, has_github: bool = False) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        avatar_url=user.avatar_url,
        has_github_connection=has_github,
        created_at=user.created_at,
    )


def _client_meta(request: Request) -> tuple[str | None, str | None]:
    user_agent = request.headers.get("User-Agent")
    ip = request.client.host if request.client else None
    return user_agent, ip


@router.get("/csrf")
async def csrf_token(
    response: Response, request: Request, settings: Settings = Depends(get_settings)
) -> dict[str, str]:
    token = request.cookies.get(settings.csrf_cookie_name) or new_csrf_token()
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=token,
        httponly=False,
        secure=settings.is_production,
        samesite="lax",
        path="/",
    )
    return {"csrf_token": token}


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
) -> Response:
    user = await service.register(
        session,
        email=payload.email,
        password=payload.password,
        display_name=payload.display_name,
    )
    raw_token = await service.issue_session(
        session, settings, user, user_agent=request.headers.get("User-Agent")
    )
    response = JSONResponse(
        status_code=status.HTTP_201_CREATED,
        content=_user_response(user).model_dump(mode="json"),
    )
    set_session_cookie(response, settings, raw_token)
    return response


@router.post("/login", response_model=UserResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
) -> Response:
    user_agent, ip = _client_meta(request)
    user, raw_token = await service.login(
        session,
        settings,
        email=payload.email,
        password=payload.password,
        user_agent=user_agent,
        ip_address=ip,
    )
    response = JSONResponse(content=_user_response(user).model_dump(mode="json"))
    set_session_cookie(response, settings, raw_token)
    return response


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
) -> Response:
    await service.logout(session, request.cookies.get(settings.session_cookie_name, ""))
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    clear_session_cookie(response, settings)
    return response


@router.get("/me", response_model=UserResponse)
async def me(
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> UserResponse:
    has_github = (
        await session.scalar(
            select(OAuthAccount.id).where(OAuthAccount.user_id == user.id).limit(1)
        )
        is not None
    )
    return _user_response(user, has_github)


@router.get("/github/start")
async def github_start(
    redis: Redis = Depends(get_redis),
    settings: Settings = Depends(get_settings),
) -> RedirectResponse:
    started = await github_oauth.start(redis, settings)
    return RedirectResponse(started.authorization_url, status_code=status.HTTP_302_FOUND)


@router.get("/github/callback")
async def github_callback(
    request: Request,
    code: str = Query(...),
    state: str = Query(...),
    redis: Redis = Depends(get_redis),
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
) -> RedirectResponse:
    user_agent, ip = _client_meta(request)
    user, raw_token = await github_oauth.handle_callback(
        session,
        redis,
        settings,
        code=code,
        state=state,
        user_agent=user_agent,
        ip_address=ip,
    )
    response = RedirectResponse("/?github=connected", status_code=status.HTTP_302_FOUND)
    set_session_cookie(response, settings, raw_token)
    return response
