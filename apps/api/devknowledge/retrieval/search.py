"""Keyword and semantic retrieval, with a portable fallback for SQLite tests."""

from __future__ import annotations

import math
import re
import uuid
from typing import Any

from sqlalchemy import or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from devknowledge.ai.embeddings import EmbeddingProvider
from devknowledge.models.code import ChunkEmbedding, CodeChunk

from .types import Candidate

_TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{1,}")


def query_terms(query: str) -> list[str]:
    return [term.lower() for term in _TOKEN_RE.findall(query)]


def _candidate(row: CodeChunk) -> Candidate:
    return Candidate(
        chunk_id=row.id,
        path=row.file_path,
        symbol_name=row.symbol_name,
        symbol_type=row.symbol_type,
        start_line=row.start_line,
        end_line=row.end_line,
        content=row.content,
        imports=list(row.imports or []),
    )


async def keyword_search(
    session: AsyncSession, repository_id: uuid.UUID, query: str, limit: int = 30
) -> list[Candidate]:
    dialect = session.get_bind().dialect.name
    if dialect == "postgresql":
        rank = text("ts_rank(code_chunks.search_vector, plainto_tsquery('english', :q)) AS rank").bindparams(q=query)
        statement = (
            select(CodeChunk, rank)
            .where(
                CodeChunk.repository_id == repository_id,
                text("code_chunks.search_vector @@ plainto_tsquery('english', :q)").bindparams(q=query),
            )
            .order_by(text("rank DESC"))
            .limit(limit)
        )
        pg_rows = (await session.execute(statement)).all()
        candidates = []
        for index, (row, score) in enumerate(pg_rows, start=1):
            candidate = _candidate(row)
            candidate.keyword_rank = index
            candidate.keyword_score = float(score or 0.0)
            candidates.append(candidate)
        return candidates

    terms = query_terms(query)
    if not terms:
        return []
    conditions = [CodeChunk.content.ilike(f"%{term}%") for term in terms]
    conditions += [CodeChunk.symbol_name.ilike(f"%{term}%") for term in terms]
    sqlite_rows = (
        (
            await session.execute(
                select(CodeChunk).where(CodeChunk.repository_id == repository_id, or_(*conditions)).limit(limit * 3)
            )
        )
        .scalars()
        .all()
    )
    ranked = []
    for row in sqlite_rows:
        haystack = f"{row.symbol_name or ''} {row.file_path} {row.content}".lower()
        score = sum(1.0 for term in set(terms) if term in haystack) / len(set(terms))
        ranked.append((score, row))
    ranked.sort(key=lambda item: item[0], reverse=True)
    candidates = []
    for index, (score, row) in enumerate(ranked[:limit], start=1):
        candidate = _candidate(row)
        candidate.keyword_rank = index
        candidate.keyword_score = score
        candidates.append(candidate)
    return candidates


def _cosine(left: list[float], right: list[float]) -> float:
    dot = sum(a * b for a, b in zip(left, right, strict=False))
    norm_left = math.sqrt(sum(a * a for a in left))
    norm_right = math.sqrt(sum(b * b for b in right))
    if not norm_left or not norm_right:
        return 0.0
    return dot / (norm_left * norm_right)


async def semantic_search(
    session: AsyncSession,
    repository_id: uuid.UUID,
    query: str,
    provider: EmbeddingProvider,
    limit: int = 30,
) -> list[Candidate]:
    vector = await provider.embed_query(query)
    dialect = session.get_bind().dialect.name
    if dialect == "postgresql":
        vector_literal = "[" + ",".join(f"{value:.8f}" for value in vector) + "]"
        distance = text("chunk_embeddings.embedding <=> CAST(:qvec AS vector)").bindparams(
            qvec=vector_literal
        )
        rows: list[Any] = list(
            (
                await session.execute(
                    select(CodeChunk, distance.label("distance"))
                    .join(ChunkEmbedding, ChunkEmbedding.chunk_id == CodeChunk.id)
                    .where(
                        CodeChunk.repository_id == repository_id,
                        ChunkEmbedding.repository_id == repository_id,
                    )
                    .order_by(text("distance ASC"))
                    .limit(limit)
                )
            ).all()
        )
        candidates = []
        for index, (row, score) in enumerate(rows, start=1):
            candidate = _candidate(row)
            candidate.vector_rank = index
            candidate.vector_score = 1.0 - float(score or 0.0)
            candidates.append(candidate)
        return candidates

    sqlite_rows = (
        await session.execute(
            select(CodeChunk, ChunkEmbedding.embedding)
            .join(ChunkEmbedding, ChunkEmbedding.chunk_id == CodeChunk.id)
            .where(
                CodeChunk.repository_id == repository_id,
                ChunkEmbedding.repository_id == repository_id,
            )
        )
    ).all()
    scored = [
        (_cosine(vector, list(embedding or [])), _candidate(row))
        for row, embedding in sqlite_rows
    ]
    scored.sort(key=lambda item: item[0], reverse=True)
    candidates = []
    for index, (score, candidate) in enumerate(scored[:limit], start=1):
        candidate.vector_rank = index
        candidate.vector_score = score
        candidates.append(candidate)
    return candidates
