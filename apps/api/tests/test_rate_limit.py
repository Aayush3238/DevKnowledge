"""Per-user rate limiter tests."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest

from devknowledge.shared.rate_limit import RateLimited, enforce_rate_limit

from .conftest import FakeRedis


async def test_limit_allows_first_request_and_blocks_second() -> None:
    redis = FakeRedis()
    settings = SimpleNamespace(environment="local")
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(settings=settings, redis=redis)))
    user = SimpleNamespace(id=uuid.uuid4())

    await enforce_rate_limit(request, user)  # type: ignore[arg-type]
    with pytest.raises(RateLimited) as error:
        await enforce_rate_limit(request, user)  # type: ignore[arg-type]
    assert error.value.status_code == 429
    assert error.value.retry_after >= 1


async def test_limit_is_per_user() -> None:
    redis = FakeRedis()
    settings = SimpleNamespace(environment="local")
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(settings=settings, redis=redis)))

    await enforce_rate_limit(request, SimpleNamespace(id=uuid.uuid4()))  # type: ignore[arg-type]
    await enforce_rate_limit(request, SimpleNamespace(id=uuid.uuid4()))  # type: ignore[arg-type]
