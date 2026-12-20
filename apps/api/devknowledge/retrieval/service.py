"""Orchestrates retrieval strategies and produces an explainable trace."""

from __future__ import annotations

import asyncio
import time
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from devknowledge.ai.embeddings import EmbeddingProvider
from devknowledge.config import Settings
from devknowledge.retrieval.context import build_context
from devknowledge.retrieval.rerank import RerankProvider, build_reranker
from devknowledge.retrieval.search import keyword_search, semantic_search
from devknowledge.retrieval.types import Candidate, RetrievalResult

RRF_K = 60


def reciprocal_rank_fusion(*rankings: list[Candidate]) -> list[Candidate]:
    fused: dict[uuid.UUID, Candidate] = {}
    for ranking in rankings:
        for index, candidate in enumerate(ranking, start=1):
            existing = fused.get(candidate.chunk_id)
            if existing is None:
                existing = Candidate(
                    chunk_id=candidate.chunk_id,
                    path=candidate.path,
                    symbol_name=candidate.symbol_name,
                    symbol_type=candidate.symbol_type,
                    start_line=candidate.start_line,
                    end_line=candidate.end_line,
                    content=candidate.content,
                    imports=list(candidate.imports),
                    keyword_rank=candidate.keyword_rank,
                    keyword_score=candidate.keyword_score,
                    vector_rank=candidate.vector_rank,
                    vector_score=candidate.vector_score,
                )
                fused[candidate.chunk_id] = existing
            existing.rrf_score += 1.0 / (RRF_K + index)
    return sorted(fused.values(), key=lambda item: item.rrf_score, reverse=True)


async def retrieve(
    session: AsyncSession,
    *,
    repository_id: uuid.UUID,
    query: str,
    settings: Settings,
    provider: EmbeddingProvider,
    mode: str = "hybrid",
    top_k: int = 8,
    rerank: bool = True,
    reranker: RerankProvider | None = None,
) -> RetrievalResult:
    started = time.perf_counter()
    keyword_task = asyncio.create_task(keyword_search(session, repository_id, query))
    semantic_task = (
        asyncio.create_task(semantic_search(session, repository_id, query, provider))
        if mode in {"semantic", "hybrid"}
        else None
    )

    keyword = await keyword_task
    semantic = await semantic_task if semantic_task else []

    if mode == "keyword":
        ordered = keyword
    elif mode == "semantic":
        ordered = semantic
    else:
        ordered = reciprocal_rank_fusion(keyword, semantic)

    finalists = ordered[:30]
    if rerank and finalists:
        finalists = await (reranker or build_reranker()).rerank(query, finalists)

    selected = finalists[:top_k]
    context, tokens = build_context(selected, settings)
    latency = round((time.perf_counter() - started) * 1000)
    return RetrievalResult(
        candidates=selected,
        context=context,
        token_count=tokens,
        latency_ms=latency,
        trace={
            "mode": mode,
            "reranked": rerank,
            "keyword_candidates": len(keyword),
            "semantic_candidates": len(semantic),
            "latency_ms": latency,
            "candidates": [candidate.as_trace() for candidate in selected],
        },
    )
