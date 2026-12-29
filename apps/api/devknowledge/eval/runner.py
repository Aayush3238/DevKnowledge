"""Reproducible evaluation runner over an indexed fixture repository."""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from devknowledge.ai.embeddings import EmbeddingProvider, build_embedding_provider
from devknowledge.ai.llm import LLMProvider, build_llm_provider
from devknowledge.config import Settings
from devknowledge.eval.dataset import EVAL_CASES, STRATEGIES, EvalCase
from devknowledge.eval.metrics import (
    citation_correctness,
    context_relevance,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)
from devknowledge.models.code import CodeChunk
from devknowledge.models.eval import EvalQuery, EvalResult, EvalRun
from devknowledge.retrieval.service import retrieve
from devknowledge.retrieval.types import Candidate


def _as_int(value: object) -> int:
    return int(value) if isinstance(value, (int, float, str)) else 0


def _as_float(value: object) -> float:
    return float(value) if isinstance(value, (int, float, str)) else 0.0


def _faithfulness(claims: list[dict[str, object]], candidates_by_id: Mapping[str, Candidate]) -> float:
    source = [claim for claim in claims if claim.get("kind") == "source"]
    if not source:
        return 1.0
    good = 0
    for claim in source:
        citations = claim.get("citations")
        if not isinstance(citations, list):
            continue
        for citation in citations:
            if not isinstance(citation, dict):
                continue
            candidate = candidates_by_id.get(str(citation.get("chunk_id")))
            if candidate is None:
                continue
            excerpt = candidate.content[:40].replace("\n", " ").strip()
            if excerpt and excerpt in str(claim.get("text", "")):
                good += 1
                break
    return good / len(source)


async def run_eval(
    session: AsyncSession,
    *,
    repository_id: uuid.UUID,
    settings: Settings,
    provider: EmbeddingProvider | None = None,
    llm: LLMProvider | None = None,
    cases: tuple[EvalCase, ...] = EVAL_CASES,
    top_k: int = 8,
    strategies: tuple[dict[str, object], ...] = STRATEGIES,
) -> dict[str, object]:
    """Run every strategy against every evaluation case and persist the measurements."""
    embeddings = provider or build_embedding_provider(settings)
    generator: LLMProvider = llm if llm is not None else build_llm_provider(settings)
    queries: list[EvalQuery] = []
    for case in cases:
        queries.append(
            EvalQuery(
                repository_id=repository_id,
                query=case.query,
                expected_files=list(case.expected_files),
                expected_symbols=list(case.expected_symbols),
                category=case.category,
                difficulty=case.difficulty,
            )
        )
    session.add_all(queries)
    await session.flush()

    report: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "top_k": top_k,
        "embedding_model": embeddings.model_id,
        "llm_model": generator.model_id,
        "strategies": {},
    }

    for strategy in strategies:
        rows: list[dict[str, object]] = []
        run = EvalRun(
            strategy=str(strategy["name"]),
            config={"mode": strategy["mode"], "rerank": strategy["rerank"], "top_k": top_k},
            metrics={},
        )
        session.add(run)
        await session.flush()
        for case, query_row in zip(cases, queries, strict=True):
            result = await retrieve(
                session,
                repository_id=repository_id,
                query=case.query,
                settings=settings,
                provider=embeddings,
                mode=str(strategy["mode"]),
                top_k=top_k,
                rerank=bool(strategy["rerank"]),
            )
            relevant_rows = (
                (
                    await session.execute(
                        select(CodeChunk).where(
                            CodeChunk.repository_id == repository_id,
                            (
                                CodeChunk.file_path.in_(case.expected_files)
                                if case.expected_files
                                else CodeChunk.file_path == "\0"
                            )
                            | (
                                CodeChunk.symbol_name.in_(case.expected_symbols)
                                if case.expected_symbols
                                else CodeChunk.symbol_name == "\0"
                            ),
                        )
                    )
                )
                .scalars()
                .all()
            )
            relevant = {row.id for row in relevant_rows}
            retrieved = [candidate.chunk_id for candidate in result.candidates]
            candidates_by_id = {str(candidate.chunk_id): candidate for candidate in result.candidates}
            answer = await generator.generate(case.query, result.candidates)
            claims = [claim.as_dict() for claim in answer.claims]
            faithfulness = _faithfulness(claims, candidates_by_id)
            citations = citation_correctness(claims, set(retrieved))
            if case.unanswerable:
                faithfulness = 1.0 if all(claim["kind"] == "unknown" for claim in claims) else 0.0
                citations = 1.0 if not any(claim.get("citations") for claim in claims) else 0.0

            metrics = {
                "precision_at_k": precision_at_k(retrieved, relevant, top_k),
                "recall_at_k": recall_at_k(retrieved, relevant, top_k),
                "mrr": reciprocal_rank(retrieved, relevant),
                "faithfulness": faithfulness,
                "citation_correctness": citations,
                "context_relevance": context_relevance(retrieved, relevant),
                "latency_ms": result.latency_ms,
                "prompt_tokens": _as_int(answer.token_usage.get("prompt_tokens", 0)),
                "completion_tokens": _as_int(answer.token_usage.get("completion_tokens", 0)),
            }
            session.add(
                EvalResult(
                    run_id=run.id,
                    query_id=query_row.id,
                    retrieved_chunk_ids=[str(value) for value in retrieved],
                    **{
                        key: metrics[key]
                        for key in (
                            "latency_ms",
                            "prompt_tokens",
                            "completion_tokens",
                            "precision_at_k",
                            "recall_at_k",
                            "mrr",
                            "faithfulness",
                            "citation_correctness",
                            "context_relevance",
                        )
                    },
                )
            )
            rows.append({"query": case.query, "category": case.category, **metrics})

        run.metrics = {
            key: round(sum(_as_float(row[key]) for row in rows) / len(rows), 4)
            for key in (
                "precision_at_k",
                "recall_at_k",
                "mrr",
                "faithfulness",
                "citation_correctness",
                "context_relevance",
                "latency_ms",
                "prompt_tokens",
                "completion_tokens",
            )
        }
        report["strategies"][str(strategy["name"])] = {
            "aggregate": run.metrics,
            "cases": rows,
        }
        await session.commit()

    return report
