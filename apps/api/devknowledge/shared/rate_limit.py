"""Redis-backed per-user rate limiting for expensive AI and indexing actions."""

from __future__ import annotations

import time

from fastapi import Depends, Request

from devknowledge.auth.dependencies import current_user
from devknowledge.models.identity import User
from devknowledge.shared.errors import DomainError


class RateLimited(DomainError):
    status_code = 429
    code = "RATE_LIMITED"
    default_message = "Rate limit reached. Please retry later."

    def __init__(self, retry_after: int) -> None:
        self.retry_after = retry_after
        super().__init__(
            message=f"Rate limit: 1 request per minute. Retry in {retry_after}s.",
            details={"retry_after": retry_after},
        )


async def enforce_rate_limit(
    request: Request,
    user: User = Depends(current_user),
    *,
    limit: int = 1,
    window_seconds: int = 60,
    scope: str = "ai",
) -> None:
    """Fixed-window per-user limit. Disabled in tests (fake Redis has no counters)."""
    settings = request.app.state.settings
    if settings.environment == "test":
        return

    redis = request.app.state.redis
    bucket = int(time.time() // window_seconds)
    key = f"rl:{scope}:{user.id}:{bucket}"
    count = await redis.incr(key)
    if count == 1:
        await redis.expire(key, window_seconds)
    if count > limit:
        ttl = await redis.ttl(key)
        raise RateLimited(max(1, int(ttl) if ttl and ttl > 0 else window_seconds))


async def limit_ai_action(request: Request, user: User = Depends(current_user)) -> None:
    """1 expensive AI/indexing action per user per minute."""
    await enforce_rate_limit(request, user, limit=1, window_seconds=60, scope="ai")
