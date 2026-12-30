"""Indexing job status and progress streaming."""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

from arq.connections import ArqRedis
from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from devknowledge.auth.dependencies import current_user
from devknowledge.models.identity import IndexingJob, Repository, User
from devknowledge.repositories.errors import RepositoryNotFound
from devknowledge.shared.dependencies import get_arq_redis, get_session
from devknowledge.shared.jobs import enqueue
from devknowledge.shared.rate_limit import limit_ai_action
from devknowledge.workspaces.service import require_workspace

router = APIRouter(tags=["indexing"])


def _serialize(job: IndexingJob) -> dict[str, object]:
    return {
        "id": str(job.id),
        "kind": job.kind,
        "trigger": job.trigger,
        "status": job.status,
        "stage": job.stage,
        "files_added": job.files_added,
        "files_modified": job.files_modified,
        "files_deleted": job.files_deleted,
        "chunks_written": job.chunks_written,
        "attempts": job.attempts,
        "error": job.error,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
    }


async def _jobs(session: AsyncSession, repository_id: uuid.UUID) -> list[IndexingJob]:
    result = await session.execute(
        select(IndexingJob).where(IndexingJob.repository_id == repository_id).order_by(IndexingJob.created_at.desc())
    )
    return list(result.scalars().all())


@router.get("/repositories/{repository_id}/indexing/jobs")
async def list_jobs(
    repository_id: uuid.UUID,
    workspace_id: uuid.UUID = Query(...),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> list[dict[str, object]]:
    await require_workspace(session, workspace_id, user.id)
    repository = await session.get(Repository, repository_id)
    if repository is None or repository.workspace_id != workspace_id:
        raise RepositoryNotFound()
    return [_serialize(job) for job in await _jobs(session, repository_id)]


@router.get("/repositories/{repository_id}/indexing/jobs/{job_id}")
async def get_job(
    repository_id: uuid.UUID,
    job_id: uuid.UUID,
    workspace_id: uuid.UUID = Query(...),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    await require_workspace(session, workspace_id, user.id)
    job = await session.get(IndexingJob, job_id)
    if job is None or job.repository_id != repository_id:
        raise RepositoryNotFound()
    return _serialize(job)


@router.post("/repositories/{repository_id}/indexing/jobs/{job_id}/retry")
async def retry_job(
    repository_id: uuid.UUID,
    job_id: uuid.UUID,
    workspace_id: uuid.UUID = Query(...),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    arq_redis: ArqRedis = Depends(get_arq_redis),
    _rate: None = Depends(limit_ai_action),
) -> JSONResponse:
    await require_workspace(session, workspace_id, user.id)
    repository = await session.get(Repository, repository_id)
    if repository is None or repository.workspace_id != workspace_id:
        raise RepositoryNotFound()
    job = await session.get(IndexingJob, job_id)
    if job is None or job.repository_id != repository_id:
        raise RepositoryNotFound()
    if job.status not in {"failed", "dead_letter", "cancelled"}:
        return JSONResponse(
            status_code=409,
            content={"error": {"code": "JOB_NOT_RETRYABLE", "message": "Only failed jobs can be retried."}},
        )

    job.status = "queued"
    job.stage = "queued"
    job.error = None
    job.finished_at = None
    await session.commit()

    name = "incremental_job" if job.kind == "incremental" else "full_index_job"
    arq_job_id = await enqueue(arq_redis, name, str(job.id))
    if arq_job_id is not None:
        job.arq_job_id = arq_job_id
        await session.commit()
    return JSONResponse(status_code=status.HTTP_202_ACCEPTED, content={"job_id": str(job.id)})


@router.get("/repositories/{repository_id}/indexing/events")
async def job_events(
    repository_id: uuid.UUID,
    workspace_id: uuid.UUID = Query(...),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> StreamingResponse:
    await require_workspace(session, workspace_id, user.id)

    async def stream() -> AsyncIterator[str]:
        deadline = datetime.now(UTC) + timedelta(seconds=60)
        last_state = ""
        while datetime.now(UTC) < deadline:
            await session.refresh(job)
            state = f"{job.status}:{job.stage}:{job.chunks_written}"
            if state != last_state:
                last_state = state
                yield f"event: progress\ndata: {json.dumps(_serialize(job))}\n\n"
            if job.status in {"succeeded", "failed", "dead_letter", "cancelled"}:
                yield f"event: {job.status}\ndata: {json.dumps(_serialize(job))}\n\n"
                return
            await asyncio.sleep(1)

    jobs = await _jobs(session, repository_id)
    if not jobs:
        raise RepositoryNotFound()
    job = jobs[0]
    return StreamingResponse(stream(), media_type="text/event-stream")
