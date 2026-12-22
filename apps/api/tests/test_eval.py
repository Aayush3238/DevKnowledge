"""Evaluation metrics and reproducible runner tests."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select

from devknowledge.ai.embeddings import DeterministicEmbeddingProvider
from devknowledge.config import Settings
from devknowledge.eval.metrics import citation_correctness, precision_at_k, recall_at_k, reciprocal_rank
from devknowledge.eval.runner import run_eval
from devknowledge.models.eval import EvalResult, EvalRun

from .test_chat import _prepare


def test_retrieval_metrics_are_computed() -> None:
    relevant = {uuid.uuid4(), uuid.uuid4()}
    retrieved = [uuid.uuid4(), next(iter(relevant)), uuid.uuid4()]
    assert precision_at_k(retrieved, relevant, 3) == 1 / 3
    assert recall_at_k(retrieved, relevant, 3) == 0.5
    assert reciprocal_rank(retrieved, relevant) == 0.5


def test_citation_correctness_rejects_unretrieved_chunks() -> None:
    good = str(uuid.uuid4())
    bad = str(uuid.uuid4())
    claims = [
        {"kind": "source", "citations": [{"chunk_id": good}]},
        {"kind": "source", "citations": [{"chunk_id": bad}]},
    ]
    assert citation_correctness(claims, {uuid.UUID(good)}) == 0.5


async def test_eval_runner_persists_measured_results(db_sessionmaker, api_client) -> None:
    _workspace_id, repository_id = await _prepare(db_sessionmaker, api_client, "eval@example.com")
    settings = Settings(environment="test")
    async with db_sessionmaker() as session:
        report = await run_eval(
            session,
            repository_id=repository_id,
            settings=settings,
            provider=DeterministicEmbeddingProvider(64),
        )
    assert set(report["strategies"]) == {"keyword", "vector", "hybrid", "hybrid_rerank"}
    for payload in report["strategies"].values():
        assert 0.0 <= payload["aggregate"]["precision_at_k"] <= 1.0
        assert payload["aggregate"]["latency_ms"] >= 0

    async with db_sessionmaker() as session:
        assert await session.scalar(select(func.count()).select_from(EvalRun)) == 4
        assert (await session.scalar(select(func.count()).select_from(EvalResult))) > 0
