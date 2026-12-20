"""Webhook signature, deduplication and incremental indexing tests."""

from __future__ import annotations

import hashlib
import hmac
import json
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from devknowledge.ai.embeddings import DeterministicEmbeddingProvider
from devknowledge.config import Settings
from devknowledge.github.client import CommitChange, GitHubClient
from devknowledge.github.webhooks import verify_signature
from devknowledge.ingestion.fetcher import RepositoryFetcher
from devknowledge.ingestion.pipeline import index_repository
from devknowledge.models.code import RepositoryFile
from devknowledge.models.identity import IndexingJob, Repository
from devknowledge.worker.jobs import incremental_job

from .conftest import csrf_headers
from .test_auth import _register
from .test_ingestion import PYTHON_SOURCE, _seed_repository, _source, _tarball

SECRET = "test-webhook-secret"


def _signed(raw: bytes, secret: str = SECRET) -> dict[str, str]:
    signature = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return {
        "X-GitHub-Event": "push",
        "X-GitHub-Delivery": "delivery-1",
        "X-Hub-Signature-256": signature,
        "Content-Type": "application/json",
    }


def _push_payload(github_id: int = 9001, before: str = "old", after: str = "new") -> dict:
    return {"repository": {"id": github_id}, "before": before, "after": after}


def test_signature_verification_rejects_forged_payloads() -> None:
    payload = b'{"a":1}'
    valid = "sha256=" + hmac.new(SECRET.encode(), payload, hashlib.sha256).hexdigest()
    assert verify_signature(payload, valid, SECRET)
    assert not verify_signature(payload, "sha256=deadbeef", SECRET)
    assert not verify_signature(payload, valid, "other-secret")


async def test_webhook_accepts_signed_push_and_rejects_forged(api_client: AsyncClient, db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        await _seed_repository(session)

    raw = json.dumps(_push_payload()).encode()
    response = await api_client.post("/webhooks/github", content=raw, headers=_signed(raw))
    assert response.status_code == 202, response.text
    assert response.json()["job_id"]

    forged = await api_client.post("/webhooks/github", content=raw, headers=_signed(raw, "wrong-secret"))
    assert forged.status_code == 401
    assert forged.json()["error"]["code"] == "INVALID_WEBHOOK_SIGNATURE"


async def test_duplicate_delivery_is_a_noop(api_client: AsyncClient, db_sessionmaker) -> None:
    async with db_sessionmaker() as session:
        await _seed_repository(session)
    raw = json.dumps(_push_payload()).encode()
    headers = _signed(raw)

    first = await api_client.post("/webhooks/github", content=raw, headers=headers)
    second = await api_client.post("/webhooks/github", content=raw, headers=headers)
    assert first.status_code == 202
    assert second.status_code == 200
    assert second.json()["duplicate"] is True

    async with db_sessionmaker() as session:
        jobs = (await session.scalars(select(IndexingJob))).all()
        assert len(jobs) == 1


async def test_incremental_job_only_reindexes_changed_files(
    db_sessionmaker, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    other_source = b"def untouched():\n    return 1\n"
    async with db_sessionmaker() as session:
        repository = await _seed_repository(session)
        await index_repository(
            session,
            repository_id=repository.id,
            commit_sha="old",
            files=[_source("src/app.py", PYTHON_SOURCE, "python"), _source("src/other.py", other_source, "python")],
            settings=settings,
            provider=DeterministicEmbeddingProvider(64),
        )

    change = CommitChange(added=[], modified=["src/app.py"], removed=["src/other.py"], status="ahead")
    monkeypatch.setattr(GitHubClient, "compare", lambda self, *a, **k: _async(change))
    monkeypatch.setattr(
        RepositoryFetcher,
        "fetch",
        lambda self, *a, **k: _async(_tarball({"src/app.py": PYTHON_SOURCE + b"\ndef new_helper():\n    return 2\n"})),
    )
    monkeypatch.setattr(
        "devknowledge.worker.jobs.build_embedding_provider",
        lambda _settings: DeterministicEmbeddingProvider(64),
    )

    async with db_sessionmaker() as session:
        repository_id = repository.id
        job = IndexingJob(
            repository_id=repository_id,
            kind="incremental",
            trigger="webhook",
            status="queued",
            base_commit_sha="old",
            target_commit_sha="new",
            external_delivery_id="delivery-incremental",
        )
        session.add(job)
        await session.commit()
        job_id = str(job.id)

    result = await incremental_job({"sessionmaker": db_sessionmaker, "settings": settings}, job_id)
    assert result["files_deleted"] == 1

    async with db_sessionmaker() as session:
        files = {
            row.path: row
            for row in (
                await session.execute(select(RepositoryFile).where(RepositoryFile.repository_id == repository_id))
            )
            .scalars()
            .all()
        }
        assert files["src/app.py"].status == "active"
        assert files["src/app.py"].commit_sha == "new"
        assert files["src/other.py"].status == "deleted"
        job = await session.get(IndexingJob, uuid.UUID(job_id))
        assert job is not None and job.status == "succeeded"
        repository = await session.get(Repository, repository_id)
        assert repository is not None and repository.last_indexed_commit_sha == "new"


async def test_failed_job_can_be_retried(api_client: AsyncClient, db_sessionmaker) -> None:
    await _register(api_client, email="retry@example.com")
    workspace_id = uuid.UUID((await api_client.get("/api/v1/workspaces")).json()[0]["id"])
    async with db_sessionmaker() as session:
        repository = Repository(
            workspace_id=workspace_id,
            github_repo_id=6006,
            owner_login="octo",
            name="retry-repo",
            full_name="octo/retry-repo",
            default_branch="main",
            html_url="https://github.com/octo/retry-repo",
            created_by=uuid.uuid4(),
        )
        session.add(repository)
        await session.flush()
        job = IndexingJob(
            repository_id=repository.id,
            kind="incremental",
            trigger="webhook",
            status="failed",
            stage="failed",
            error={"type": "ValueError", "message": "boom"},
        )
        session.add(job)
        await session.commit()
        repository_id, job_id = repository.id, job.id

    headers = await csrf_headers(api_client)
    response = await api_client.post(
        f"/api/v1/repositories/{repository_id}/indexing/jobs/{job_id}/retry?workspace_id={workspace_id}",
        headers=headers,
    )
    assert response.status_code == 202, response.text
    async with db_sessionmaker() as session:
        updated = await session.get(IndexingJob, job_id)
        assert updated is not None and updated.status == "queued"
        assert updated.error is None


async def _async(value):
    return value
