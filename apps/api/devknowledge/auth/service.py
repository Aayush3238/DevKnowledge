"""Registration, login, logout and session resolution.

Business logic lives here; routes only translate HTTP to these calls.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from devknowledge.config import Settings
from devknowledge.models.identity import Session, User, Workspace, WorkspaceMember
from devknowledge.security.passwords import hash_password, verify_password
from devknowledge.security.tokens import hash_session_token, new_session_token

from .errors import EmailAlreadyUsed, InvalidCredentials, InvalidSession


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "workspace"


async def register(
    session: AsyncSession,
    *,
    email: str,
    password: str,
    display_name: str,
) -> User:
    email = email.strip().lower()
    existing = await session.scalar(select(User).where(User.email == email))
    if existing is not None:
        raise EmailAlreadyUsed()

    user = User(
        email=email,
        display_name=display_name.strip(),
        password_hash=hash_password(password),
    )
    session.add(user)
    await session.flush()

    base_slug = _slugify(display_name or email.split("@")[0])
    slug = base_slug
    suffix = 2
    while await session.scalar(select(Workspace).where(Workspace.slug == slug)) is not None:
        slug = f"{base_slug}-{suffix}"
        suffix += 1

    workspace = Workspace(name=f"{user.display_name}'s workspace", slug=slug, owner_user_id=user.id)
    session.add(workspace)
    await session.flush()
    session.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner"))
    await session.commit()
    await session.refresh(user)
    return user


async def login(
    session: AsyncSession,
    settings: Settings,
    *,
    email: str,
    password: str,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> tuple[User, str]:
    user = await session.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None or not user.password_hash or not verify_password(user.password_hash, password):
        raise InvalidCredentials()
    if not user.is_active:
        raise InvalidCredentials()

    raw_token = new_session_token()
    session.add(
        Session(
            user_id=user.id,
            token_hash=hash_session_token(raw_token),
            expires_at=datetime.now(UTC) + timedelta(seconds=settings.session_ttl_seconds),
            user_agent=user_agent,
            ip_address=ip_address,
        )
    )
    user.last_login_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(user)
    return user, raw_token


async def logout(session: AsyncSession, raw_token: str) -> None:
    token_hash = hash_session_token(raw_token)
    record = await session.scalar(
        select(Session).where(Session.token_hash == token_hash, Session.revoked_at.is_(None))
    )
    if record is not None:
        record.revoked_at = datetime.now(UTC)
        await session.commit()


async def user_from_token(session: AsyncSession, raw_token: str | None) -> User | None:
    if not raw_token:
        return None
    token_hash = hash_session_token(raw_token)
    record = await session.scalar(
        select(Session).where(
            Session.token_hash == token_hash,
            Session.revoked_at.is_(None),
            Session.expires_at > datetime.now(UTC),
        )
    )
    if record is None:
        return None
    user = await session.get(User, record.user_id)
    if user is None or not user.is_active:
        return None
    return user


async def create_oauth_user(
    session: AsyncSession,
    *,
    github_id: int,
    email: str,
    display_name: str,
    avatar_url: str | None,
) -> User:
    """Create a user plus a personal workspace for a first-time GitHub login."""
    user = User(
        email=email,
        display_name=display_name,
        avatar_url=avatar_url,
        github_id=github_id,
    )
    session.add(user)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise EmailAlreadyUsed() from exc

    slug = _slugify(display_name or email.split("@")[0])
    suffix = 2
    while await session.scalar(select(Workspace).where(Workspace.slug == slug)) is not None:
        slug = f"{_slugify(display_name)}-{suffix}"
        suffix += 1
    workspace = Workspace(name=f"{display_name}'s workspace", slug=slug, owner_user_id=user.id)
    session.add(workspace)
    await session.flush()
    session.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner"))
    await session.commit()
    await session.refresh(user)
    return user


async def issue_session(
    session: AsyncSession,
    settings: Settings,
    user: User,
    *,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> str:
    raw_token = new_session_token()
    session.add(
        Session(
            user_id=user.id,
            token_hash=hash_session_token(raw_token),
            expires_at=datetime.now(UTC) + timedelta(seconds=settings.session_ttl_seconds),
            user_agent=user_agent,
            ip_address=ip_address,
        )
    )
    user.last_login_at = datetime.now(UTC)
    await session.commit()
    return raw_token


async def require_user(session: AsyncSession, raw_token: str | None) -> User:
    user = await user_from_token(session, raw_token)
    if user is None:
        raise InvalidSession()
    return user
