"""GitHub OAuth flow: state verification, account linking, encrypted token storage."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlencode

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from devknowledge.config import Settings
from devknowledge.github.client import GitHubClient
from devknowledge.models.identity import OAuthAccount, User
from devknowledge.security.crypto import build_cipher
from devknowledge.security.tokens import new_csrf_token

from . import service as auth_service
from .errors import InvalidOAuthState


@dataclass(frozen=True)
class OAuthStart:
    authorization_url: str
    state: str


def build_authorization_url(settings: Settings, state: str) -> str:
    query = urlencode(
        {
            "client_id": settings.github_client_id,
            "redirect_uri": settings.github_oauth_redirect_uri,
            "scope": "read:user user:email",
            "state": state,
            "allow_signup": "true",
        }
    )
    return f"https://github.com/login/oauth/authorize?{query}"


async def start(redis: Redis, settings: Settings) -> OAuthStart:
    state = new_csrf_token()
    await redis.set(f"oauth:state:{state}", "1", ex=settings.oauth_state_ttl_seconds)
    return OAuthStart(build_authorization_url(settings, state), state)


async def _consume_state(redis: Redis, state: str) -> bool:
    pipe = redis.pipeline()
    pipe.get(f"oauth:state:{state}")
    pipe.delete(f"oauth:state:{state}")
    results = await pipe.execute()
    return results[0] is not None


async def handle_callback(
    session: AsyncSession,
    redis: Redis,
    settings: Settings,
    *,
    code: str,
    state: str,
    client: GitHubClient | None = None,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> tuple[User, str]:
    if not await _consume_state(redis, state):
        raise InvalidOAuthState()

    owns_client = client is None
    client = client or GitHubClient(settings)
    try:
        token, scopes = await client.exchange_code(code)
        identity = await client.get_identity(token)
        email = await client.get_primary_email(token)
    finally:
        if owns_client:
            await client.aclose()

    email = email or f"{identity.github_id}+{identity.login}@users.noreply.github.com"
    cipher = build_cipher(settings)
    encrypted = cipher.encrypt(token)

    account = await session.scalar(
        select(OAuthAccount).where(
            OAuthAccount.provider == "github",
            OAuthAccount.provider_account_id == str(identity.github_id),
        )
    )
    if account is not None:
        user = await session.get(User, account.user_id)
        if user is None:
            raise InvalidOAuthState(message="Linked user no longer exists.")
        account.access_token_enc = encrypted
        account.scopes = scopes
    else:
        user = await session.scalar(select(User).where(User.github_id == identity.github_id))
        if user is None:
            user = await session.scalar(select(User).where(User.email == email))
        if user is None:
            user = await auth_service.create_oauth_user(
                session,
                github_id=identity.github_id,
                email=email,
                display_name=identity.name or identity.login,
                avatar_url=identity.avatar_url,
            )
        else:
            user.github_id = identity.github_id
        session.add(
            OAuthAccount(
                user_id=user.id,
                provider="github",
                provider_account_id=str(identity.github_id),
                access_token_enc=encrypted,
                scopes=scopes,
            )
        )

    raw_session_token = await auth_service.issue_session(
        session, settings, user, user_agent=user_agent, ip_address=ip_address
    )
    return user, raw_session_token
