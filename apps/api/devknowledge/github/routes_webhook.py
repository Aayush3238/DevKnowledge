"""Signed GitHub push webhook endpoint."""

from __future__ import annotations

import json

from arq.connections import ArqRedis
from fastapi import APIRouter, Depends, Header, Request, status
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from devknowledge.config import Settings
from devknowledge.github.webhooks import verify_signature
from devknowledge.models.identity import IndexingJob, Repository
from devknowledge.shared.dependencies import get_arq_redis, get_redis, get_session, get_settings
from devknowledge.shared.errors import envelope
from devknowledge.shared.jobs import enqueue

router = APIRouter(tags=["webhooks"])


@router.post("/webhooks/github")
async def github_webhook(
    request: Request,
    x_github_event: str | None = Header(default=None, alias="X-GitHub-Event"),
    x_github_delivery: str | None = Header(default=None, alias="X-GitHub-Delivery"),
    x_hub_signature_256: str | None = Header(default=None, alias="X-Hub-Signature-256"),
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis),
    arq_redis: ArqRedis = Depends(get_arq_redis),
    settings: Settings = Depends(get_settings),
) -> JSONResponse:
    raw = await request.body()
    if not verify_signature(raw, x_hub_signature_256, settings.github_webhook_secret):
        return JSONResponse(
            status_code=401,
            content=envelope("INVALID_WEBHOOK_SIGNATURE", "Webhook signature is invalid."),
        )

    if x_github_event != "push" or not x_github_delivery:
        return JSONResponse(status_code=200, content={"ignored": True, "reason": "unsupported_event"})

    dedupe_key = f"webhook:{x_github_delivery}"
    if await redis.exists(dedupe_key):
        return JSONResponse(status_code=200, content={"duplicate": True})
    await redis.set(dedupe_key, "1", ex=86_400)

    payload = json.loads(raw)
    head = str(payload.get("after", ""))
    base = str(payload.get("before", ""))
    if not head or head.startswith("0" * 40) or head == base:
        return JSONResponse(status_code=200, content={"ignored": True, "reason": "no_change"})

    github_id = payload.get("repository", {}).get("id")
    repository = None
    if github_id is not None:
        repository = await session.scalar(
            select(Repository).where(
                Repository.github_repo_id == int(github_id),
                Repository.deleted_at.is_(None),
            )
        )
    if repository is None:
        return JSONResponse(status_code=200, content={"ignored": True, "reason": "unknown_repository"})

    job = IndexingJob(
        repository_id=repository.id,
        kind="incremental",
        trigger="webhook",
        status="queued",
        external_delivery_id=x_github_delivery,
        base_commit_sha=base,
        target_commit_sha=head,
    )
    session.add(job)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        return JSONResponse(status_code=200, content={"duplicate": True})

    arq_job_id = await enqueue(arq_redis, "incremental_job", str(job.id))
    if arq_job_id is not None:
        job.arq_job_id = arq_job_id
        await session.commit()

    return JSONResponse(
        status_code=status.HTTP_202_ACCEPTED,
        content={"job_id": str(job.id), "base": base, "head": head},
    )
