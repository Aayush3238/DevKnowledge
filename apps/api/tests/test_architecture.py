"""Architecture graph, flow, impact and endpoint discovery tests."""

from __future__ import annotations

import uuid

from httpx import AsyncClient
from sqlalchemy import select

from devknowledge.ai.embeddings import DeterministicEmbeddingProvider
from devknowledge.config import Settings
from devknowledge.ingestion.pipeline import index_repository
from devknowledge.models.code import CodeSymbol
from devknowledge.models.identity import Repository

from .conftest import csrf_headers
from .test_auth import _register
from .test_ingestion import PYTHON_SOURCE, _source

ROUTED_SOURCE = b"""from fastapi import APIRouter

router = APIRouter()


@router.get("/users/{user_id}")
def get_user(user_id: int):
    return {"id": user_id}


@router.post("/users")
def create_user():
    return {}
"""


async def _prepare(db_sessionmaker, api_client: AsyncClient, email: str, source: bytes = PYTHON_SOURCE):
    await _register(api_client, email=email)
    workspace_id = uuid.UUID((await api_client.get("/api/v1/workspaces")).json()[0]["id"])
    async with db_sessionmaker() as session:
        repository = Repository(
            workspace_id=workspace_id,
            github_repo_id=8000,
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
            files=[_source("src/app.py", source, "python")],
            settings=Settings(environment="test"),
            provider=DeterministicEmbeddingProvider(64),
        )
        await session.commit()
        repository_id = repository.id
    return workspace_id, repository_id


async def test_overview_tree_and_graph(api_client: AsyncClient, db_sessionmaker) -> None:
    workspace_id, repository_id = await _prepare(db_sessionmaker, api_client, "arch@example.com")
    base = f"/api/v1/repositories/{repository_id}/architecture"
    suffix = f"?workspace_id={workspace_id}"

    overview = await api_client.get(f"{base}/overview{suffix}")
    assert overview.status_code == 200
    assert overview.json()["files"] == 1
    assert "python" in overview.json()["languages"]

    tree = await api_client.get(f"{base}/tree{suffix}")
    assert tree.json()["nodes"][0]["path"] == "src/app.py"

    graph = await api_client.get(f"{base}/graph{suffix}")
    body = graph.json()
    assert body["nodes"] and body["edges"]
    assert any(edge["type"] == "defines" for edge in body["edges"])
    assert any(edge["type"] == "imports" for edge in body["edges"])


async def test_flow_and_impact_are_grounded(api_client: AsyncClient, db_sessionmaker) -> None:
    workspace_id, repository_id = await _prepare(db_sessionmaker, api_client, "flow@example.com")
    async with db_sessionmaker() as session:
        symbol_id = await session.scalar(select(CodeSymbol.id).where(CodeSymbol.name == "top_level"))
    assert symbol_id is not None
    base = f"/api/v1/repositories/{repository_id}/architecture"
    suffix = f"?workspace_id={workspace_id}&symbol_id={symbol_id}"

    flow = await api_client.get(f"{base}/flows{suffix}")
    assert flow.status_code == 200
    assert flow.json()["root"] == "top_level"

    impact = await api_client.get(f"{base}/impact{suffix}")
    assert impact.status_code == 200
    assert impact.json()["symbol"] == "top_level"
    assert "src/app.py" in impact.json()["affected_files"] or impact.json()["affected_files"] == []


async def test_endpoint_discovery_and_tools(api_client: AsyncClient, db_sessionmaker) -> None:
    workspace_id, repository_id = await _prepare(db_sessionmaker, api_client, "routes@example.com", ROUTED_SOURCE)
    headers = await csrf_headers(api_client)

    endpoints = await api_client.get(
        f"/api/v1/repositories/{repository_id}/tools/find-endpoints?workspace_id={workspace_id}&query=users"
    )
    assert endpoints.status_code == 200
    methods = {item["method"] for item in endpoints.json()["items"]}
    assert {"GET", "POST"} <= methods

    summary = await api_client.post(
        f"/api/v1/repositories/{repository_id}/tools/summarize?workspace_id={workspace_id}",
        headers=headers,
    )
    assert summary.status_code == 200
    assert summary.json()["symbols"] >= 2
