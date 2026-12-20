"""Conversation and grounded answering API tests."""

from __future__ import annotations

import uuid

from httpx import AsyncClient

from devknowledge.ai.embeddings import DeterministicEmbeddingProvider
from devknowledge.config import Settings
from devknowledge.ingestion.pipeline import index_repository
from devknowledge.models.identity import Repository

from .conftest import csrf_headers
from .test_auth import _register
from .test_ingestion import PYTHON_SOURCE, _source


async def _prepare(db_sessionmaker, api_client: AsyncClient, email: str) -> tuple[uuid.UUID, uuid.UUID]:
    await _register(api_client, email=email)
    workspaces = (await api_client.get("/api/v1/workspaces")).json()
    workspace_id = uuid.UUID(workspaces[0]["id"])

    async with db_sessionmaker() as session:
        repository = Repository(
            workspace_id=workspace_id,
            github_repo_id=7000,
            owner_login="octo",
            name="demo",
            full_name="octo/demo",
            default_branch="main",
            html_url="https://github.com/octo/demo",
            status="indexed",
            created_by=uuid.uuid4(),
        )
        session.add(repository)
        await session.flush()
        await index_repository(
            session,
            repository_id=repository.id,
            commit_sha="sha1",
            files=[_source("src/app.py", PYTHON_SOURCE, "python")],
            settings=Settings(environment="test"),
            provider=DeterministicEmbeddingProvider(64),
        )
        await session.commit()
        repository_id = repository.id
    return workspace_id, repository_id


async def test_grounded_answer_with_citations_and_history(api_client: AsyncClient, db_sessionmaker) -> None:
    workspace_id, repository_id = await _prepare(db_sessionmaker, api_client, "asker@example.com")
    headers = await csrf_headers(api_client)
    created = await api_client.post(
        f"/api/v1/repositories/{repository_id}/conversations?workspace_id={workspace_id}",
        json={"title": "Auth flow"},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    conversation_id = created.json()["id"]

    headers = await csrf_headers(api_client)
    response = await api_client.post(
        f"/api/v1/conversations/{conversation_id}/messages/sync"
        f"?repository_id={repository_id}&workspace_id={workspace_id}",
        json={"content": "Explain the top_level function", "mode": "hybrid", "top_k": 3},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["answer"]["claims"]
    assert all(claim["kind"] in {"source", "inference", "unknown"} for claim in body["answer"]["claims"])
    assert body["retrieval"]["candidates"]
    assert body["answer"]["token_usage"]

    history = await api_client.get(
        f"/api/v1/conversations/{conversation_id}?repository_id={repository_id}&workspace_id={workspace_id}"
    )
    assert history.status_code == 200
    assert [message["role"] for message in history.json()] == ["user", "assistant"]


async def test_answer_stream_emits_sse_events(api_client: AsyncClient, db_sessionmaker) -> None:
    workspace_id, repository_id = await _prepare(db_sessionmaker, api_client, "stream@example.com")
    headers = await csrf_headers(api_client)
    created = await api_client.post(
        f"/api/v1/repositories/{repository_id}/conversations?workspace_id={workspace_id}",
        json={},
        headers=headers,
    )
    conversation_id = created.json()["id"]

    headers = await csrf_headers(api_client)
    response = await api_client.post(
        f"/api/v1/conversations/{conversation_id}/messages?repository_id={repository_id}&workspace_id={workspace_id}",
        json={"content": "What does Service.run do?"},
        headers=headers,
    )
    assert response.status_code == 200
    assert "event: sources" in response.text
    assert "event: delta" in response.text
    assert "event: answer" in response.text
    assert "event: done" in response.text


async def test_other_user_cannot_read_conversation(api_client: AsyncClient, db_sessionmaker) -> None:
    workspace_id, repository_id = await _prepare(db_sessionmaker, api_client, "owner@example.com")
    headers = await csrf_headers(api_client)
    created = await api_client.post(
        f"/api/v1/repositories/{repository_id}/conversations?workspace_id={workspace_id}",
        json={},
        headers=headers,
    )
    conversation_id = created.json()["id"]

    await _register(api_client, email="intruder@example.com")
    response = await api_client.get(
        f"/api/v1/conversations/{conversation_id}?repository_id={repository_id}&workspace_id={workspace_id}"
    )
    assert response.status_code == 404
