"""End-to-end worker job test with stubbed network and embeddings."""

from __future__ import annotations

import uuid

import pytest

from devknowledge.ai.embeddings import DeterministicEmbeddingProvider
from devknowledge.github.client import GitHubClient
from devknowledge.ingestion.fetcher import RepositoryFetcher
from devknowledge.models.identity import IndexingJob
from devknowledge.worker.jobs import full_index_job

from .test_ingestion import PYTHON_SOURCE, _seed_repository, _tarball


async def test_full_index_job_indexes_a_repository(db_sessionmaker, settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(GitHubClient, "get_commit_sha", lambda self, *a, **k: _async("abc123"))
    monkeypatch.setattr(
        RepositoryFetcher,
        "fetch",
        lambda self, *a, **k: _async(_tarball({"src/app.py": PYTHON_SOURCE})),
    )
    monkeypatch.setattr(
        "devknowledge.worker.jobs.build_embedding_provider",
        lambda _settings: DeterministicEmbeddingProvider(64),
    )

    async with db_sessionmaker() as session:
        repository = await _seed_repository(session)
        job = IndexingJob(repository_id=repository.id, kind="full", trigger="manual", status="queued")
        session.add(job)
        await session.commit()
        job_id = str(job.id)

    ctx = {"sessionmaker": db_sessionmaker, "settings": settings}
    result = await full_index_job(ctx, job_id)

    assert result["chunks_written"] > 0
    async with db_sessionmaker() as session:
        updated_job = await session.get(IndexingJob, uuid.UUID(job_id))
        assert updated_job is not None
        assert updated_job.status == "succeeded"
        assert updated_job.stage == "done"


async def _async(value):
    return value
