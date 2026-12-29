"""Retrieval strategy and citation validation tests."""

from __future__ import annotations

import uuid

from devknowledge.ai.answers import Answer, Claim, validate_answer
from devknowledge.ai.embeddings import DeterministicEmbeddingProvider
from devknowledge.config import Settings
from devknowledge.ingestion.pipeline import index_repository
from devknowledge.retrieval.service import reciprocal_rank_fusion, retrieve
from devknowledge.retrieval.types import Candidate

from .conftest import csrf_headers
from .test_chat import _prepare
from .test_ingestion import PYTHON_SOURCE, _seed_repository, _source


def test_postgres_semantic_expression_compiles() -> None:
    from sqlalchemy import select, text
    from sqlalchemy.dialects import postgresql

    from devknowledge.models.code import CodeChunk

    distance = text("chunk_embeddings.embedding <=> CAST(:qvec AS vector) AS distance").bindparams(
        qvec="[0.1,0.2]"
    )
    statement = select(CodeChunk, distance).order_by(text("distance ASC"))
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "<=>" in sql and "AS distance" in sql


async def _indexed_repository(db_sessionmaker):
    settings = Settings(environment="test")
    provider = DeterministicEmbeddingProvider(64)
    async with db_sessionmaker() as session:
        repository = await _seed_repository(session)
        await index_repository(
            session,
            repository_id=repository.id,
            commit_sha="sha1",
            files=[_source("src/app.py", PYTHON_SOURCE, "python")],
            settings=settings,
            provider=provider,
        )
        return repository.id


async def test_all_retrieval_modes_return_explainable_traces(db_sessionmaker) -> None:
    repository_id = await _indexed_repository(db_sessionmaker)
    settings = Settings(environment="test")
    provider = DeterministicEmbeddingProvider(64)
    async with db_sessionmaker() as session:
        for mode in ("keyword", "semantic", "hybrid"):
            result = await retrieve(
                session,
                repository_id=repository_id,
                query="top_level function",
                settings=settings,
                provider=provider,
                mode=mode,
                top_k=3,
            )
            assert result.trace["mode"] == mode
            assert result.trace["candidates"]
            assert all("chunk_id" in item for item in result.trace["candidates"])
            assert result.token_count > 0


async def test_rrf_merges_both_rankings() -> None:
    shared = Candidate(
        chunk_id=uuid.uuid4(),
        path="a.py",
        symbol_name=None,
        symbol_type=None,
        start_line=1,
        end_line=2,
        content="x",
        imports=[],
    )
    unique = Candidate(
        chunk_id=uuid.uuid4(),
        path="b.py",
        symbol_name=None,
        symbol_type=None,
        start_line=1,
        end_line=2,
        content="y",
        imports=[],
    )
    fused = reciprocal_rank_fusion([shared], [shared, unique])
    assert len(fused) == 2
    assert fused[0].chunk_id == shared.chunk_id
    assert fused[0].rrf_score > fused[1].rrf_score


async def test_search_endpoint_returns_scored_results(db_sessionmaker, api_client) -> None:
    workspace_id, repository_id = await _prepare(db_sessionmaker, api_client, "search@example.com")
    headers = await csrf_headers(api_client)
    response = await api_client.post(
        f"/api/v1/repositories/{repository_id}/search?workspace_id={workspace_id}",
        json={"query": "top_level function", "mode": "hybrid", "top_k": 3},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["results"]
    assert "keyword_rank" in body["results"][0]["scores"]
    assert body["trace"]["mode"] == "hybrid"


async def test_invalid_citations_are_downgraded_to_unknown() -> None:
    candidate = Candidate(
        chunk_id=uuid.uuid4(),
        path="a.py",
        symbol_name="f",
        symbol_type="function",
        start_line=1,
        end_line=5,
        content="code",
        imports=[],
    )
    answer = Answer(
        content="fabricated reference",
        claims=[
            Claim(
                kind="source",
                text="fabricated reference",
                citations=[{"chunk_id": str(uuid.uuid4()), "path": "missing.py", "start_line": 1, "end_line": 2}],
            )
        ],
        citations=[],
        token_usage={},
    )
    validated = validate_answer(answer, [candidate])
    assert validated.claims[0].kind == "unknown"
    assert validated.citations == []
