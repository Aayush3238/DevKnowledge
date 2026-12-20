"""Retrieval value objects and explainability metadata."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field


@dataclass
class Candidate:
    chunk_id: uuid.UUID
    path: str
    symbol_name: str | None
    symbol_type: str | None
    start_line: int
    end_line: int
    content: str
    imports: list[str]
    keyword_rank: int | None = None
    keyword_score: float = 0.0
    vector_rank: int | None = None
    vector_score: float = 0.0
    rrf_score: float = 0.0
    rerank_score: float | None = None

    @property
    def citation(self) -> dict[str, object]:
        return {
            "chunk_id": str(self.chunk_id),
            "path": self.path,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "symbol_name": self.symbol_name,
        }

    def as_trace(self) -> dict[str, object]:
        return {
            "chunk_id": str(self.chunk_id),
            "path": self.path,
            "keyword_rank": self.keyword_rank,
            "keyword_score": round(self.keyword_score, 4),
            "vector_rank": self.vector_rank,
            "vector_score": round(self.vector_score, 4),
            "rrf_score": round(self.rrf_score, 5),
            "rerank_score": round(self.rerank_score, 4) if self.rerank_score is not None else None,
        }


@dataclass
class RetrievalResult:
    candidates: list[Candidate] = field(default_factory=list)
    context: str = ""
    token_count: int = 0
    latency_ms: int = 0
    trace: dict[str, object] = field(default_factory=dict)
