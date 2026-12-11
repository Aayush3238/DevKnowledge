"""Background indexing jobs executed by the ARQ worker."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from devknowledge.ai.embeddings import build_embedding_provider
from devknowledge.config import Settings
from devknowledge.github.client import GitHubClient
from devknowledge.ingestion.archive import extract_tarball
from devknowledge.ingestion.fetcher import RepositoryFetcher
from devknowledge.ingestion.pipeline import index_repository, prune_files
from devknowledge.models.identity import IndexingJob, Repository
from devknowledge.shared.logging import get_logger

logger = get_logger(__name__)


async def _progress(
    job_id: uuid.UUID, sessionmaker: async_sessionmaker[AsyncSession]
) -> Callable[[str, int, int], Awaitable[None]]:
    async def report(stage: str, done: int, total: int) -> None:
        async with sessionmaker() as session:
            job = await session.get(IndexingJob, job_id)
            if job is not None:
                job.stage = stage
                if stage == "parse":
                    job.files_modified = done
                elif stage == "embed":
                    job.chunks_written = done
                await session.commit()

    return report


async def full_index_job(ctx: dict[str, Any], job_id: str) -> dict[str, Any]:
    """Full repository index. Idempotent: re-running produces no duplicate rows."""
    sessionmaker = ctx["sessionmaker"]
    settings: Settings = ctx["settings"]
    parsed_id = uuid.UUID(job_id)

    async with sessionmaker() as session:
        job = await session.get(IndexingJob, parsed_id)
        if job is None:
            raise ValueError(f"Indexing job {job_id} does not exist")
        repository = await session.get(Repository, job.repository_id)
        if repository is None:
            raise ValueError(f"Repository for job {job_id} does not exist")
        job.status = "running"
        job.stage = "fetch"
        job.started_at = datetime.now(UTC)
        job.attempts += 1
        await session.commit()
        owner, name, branch = repository.owner_login, repository.name, repository.default_branch

    try:
        github = GitHubClient(settings)
        fetcher = RepositoryFetcher(settings)
        try:
            commit_sha = await github.get_commit_sha("", owner, name, branch)
            archive = await fetcher.fetch(owner, name, branch)
        finally:
            await github.aclose()
            await fetcher.aclose()

        files, skipped = extract_tarball(archive, settings)
        provider = build_embedding_provider(settings)
        async with sessionmaker() as session:
            job = await session.get(IndexingJob, parsed_id)
            assert job is not None
            result = await index_repository(
                session,
                repository_id=job.repository_id,
                commit_sha=commit_sha,
                files=files,
                settings=settings,
                provider=provider,
                skipped=skipped,
                progress=await _progress(parsed_id, sessionmaker),
            )
            repository = await session.get(Repository, job.repository_id)
            assert repository is not None
            repository.status = "indexed"
            repository.last_indexed_commit_sha = commit_sha
            repository.indexed_at = datetime.now(UTC)
            job.status = "succeeded"
            job.stage = "done"
            job.files_added = result.files_indexed
            job.chunks_written = result.chunks_written
            job.finished_at = datetime.now(UTC)
            await session.commit()
    except Exception as exc:  # noqa: BLE001 - job state must be recorded before retry
        async with sessionmaker() as session:
            job = await session.get(IndexingJob, parsed_id)
            if job is not None:
                job.status = "failed"
                job.stage = "failed"
                job.error = {"type": type(exc).__name__, "message": str(exc)}
                job.finished_at = datetime.now(UTC)
                await session.commit()
        logger.error("Indexing failed", extra={"job_id": job_id, "error_type": type(exc).__name__})
        raise

    logger.info(
        "Indexing completed",
        extra={"job_id": job_id, "chunks": result.chunks_written, "files": result.files_indexed},
    )
    return {
        "job_id": job_id,
        "files_indexed": result.files_indexed,
        "chunks_written": result.chunks_written,
        "symbols_written": result.symbols_written,
    }


async def incremental_job(ctx: dict[str, Any], job_id: str) -> dict[str, Any]:
    """Process a webhook delivery: re-index only changed files, prune deleted ones."""
    sessionmaker = ctx["sessionmaker"]
    settings: Settings = ctx["settings"]
    parsed_id = uuid.UUID(job_id)

    async with sessionmaker() as session:
        job = await session.get(IndexingJob, parsed_id)
        if job is None:
            raise ValueError(f"Indexing job {job_id} does not exist")
        repository = await session.get(Repository, job.repository_id)
        if repository is None:
            raise ValueError(f"Repository for job {job_id} does not exist")
        job.status = "running"
        job.stage = "compare"
        job.started_at = datetime.now(UTC)
        job.attempts += 1
        await session.commit()
        owner, name = repository.owner_login, repository.name
        base = job.base_commit_sha or repository.last_indexed_commit_sha
        head = job.target_commit_sha or ""

    try:
        if not head or not base or base == head:
            await _finish_empty_job(sessionmaker, parsed_id, repository.id, base or head)
            return {"job_id": job_id, "files_indexed": 0, "chunks_written": 0, "reason": "no_change"}

        github = GitHubClient(settings)
        try:
            change = await github.compare("", owner, name, base, head)
        finally:
            await github.aclose()

        if change.status not in {"ahead", "identical"}:
            await _finish_empty_job(sessionmaker, parsed_id, repository.id, base, reason="stale")
            return {"job_id": job_id, "files_indexed": 0, "chunks_written": 0, "reason": "stale"}

        changed = set(change.added) | set(change.modified)
        provider = build_embedding_provider(settings)
        result = None
        if changed:
            fetcher = RepositoryFetcher(settings)
            try:
                archive = await fetcher.fetch(owner, name, head)
            finally:
                await fetcher.aclose()
            files, skipped = extract_tarball(archive, settings, path_filter=changed)
            async with sessionmaker() as session:
                job = await session.get(IndexingJob, parsed_id)
                assert job is not None
                result = await index_repository(
                    session,
                    repository_id=job.repository_id,
                    commit_sha=head,
                    files=files,
                    settings=settings,
                    provider=provider,
                    skipped=skipped,
                    progress=await _progress(parsed_id, sessionmaker),
                    replace_all=False,
                )
                job.files_added = len(change.added)
                job.files_modified = len(change.modified)
                job.files_deleted = len(change.removed)
                job.chunks_written = result.chunks_written
                await session.commit()

        async with sessionmaker() as session:
            if change.removed:
                await prune_files(session, repository.id, change.removed)
            repository = await session.get(Repository, repository.id)
            job = await session.get(IndexingJob, parsed_id)
            assert repository is not None and job is not None
            repository.last_indexed_commit_sha = head
            repository.indexed_at = datetime.now(UTC)
            job.status = "succeeded"
            job.stage = "done"
            job.finished_at = datetime.now(UTC)
            job.chunks_written = result.chunks_written if result else 0
            await session.commit()
    except Exception as exc:  # noqa: BLE001
        async with sessionmaker() as session:
            job = await session.get(IndexingJob, parsed_id)
            if job is not None:
                job.status = "failed"
                job.stage = "failed"
                job.error = {"type": type(exc).__name__, "message": str(exc)}
                job.finished_at = datetime.now(UTC)
                await session.commit()
        logger.error("Incremental indexing failed", extra={"job_id": job_id, "error_type": type(exc).__name__})
        raise

    return {
        "job_id": job_id,
        "files_indexed": len(changed),
        "files_deleted": len(change.removed),
        "chunks_written": result.chunks_written if result else 0,
    }


async def _finish_empty_job(
    sessionmaker: async_sessionmaker[AsyncSession],
    job_id: uuid.UUID,
    repository_id: uuid.UUID,
    sha: str,
    reason: str = "no_change",
) -> None:
    async with sessionmaker() as session:
        job = await session.get(IndexingJob, job_id)
        repository = await session.get(Repository, repository_id)
        if job is not None:
            job.status = "succeeded"
            job.stage = "done"
            job.finished_at = datetime.now(UTC)
            job.error = {"reason": reason}
        if repository is not None and sha:
            repository.last_indexed_commit_sha = sha
        await session.commit()
