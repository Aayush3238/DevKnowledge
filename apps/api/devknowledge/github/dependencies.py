"""Resolve the current user's encrypted GitHub credential server-side."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from devknowledge.auth.dependencies import current_user
from devknowledge.config import Settings
from devknowledge.models.identity import OAuthAccount, User
from devknowledge.security.crypto import build_cipher
from devknowledge.shared.dependencies import get_session, get_settings

from .errors import GitHubNotConnected


@dataclass(frozen=True)
class GitHubCredential:
    token: str
    account_id: uuid.UUID


async def github_credential(
    user: User = Depends(current_user),
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
) -> GitHubCredential:
    account = await session.scalar(
        select(OAuthAccount).where(
            OAuthAccount.user_id == user.id, OAuthAccount.provider == "github"
        )
    )
    if account is None:
        raise GitHubNotConnected()
    token = build_cipher(settings).decrypt(account.access_token_enc)
    return GitHubCredential(token=token, account_id=account.id)
