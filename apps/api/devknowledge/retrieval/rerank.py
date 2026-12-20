"""Reranking abstraction with a deterministic lexical cross-encoder substitute."""

from __future__ import annotations

import math
import re
from typing import Protocol, runtime_checkable

from devknowledge.retrieval.search import query_terms
from devknowledge.retrieval.types import Candidate

_TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]+")


@runtime_checkable
class RerankProvider(Protocol):
    model_id: str

    async def rerank(self, query: str, candidates: list[Candidate]) -> list[Candidate]: ...


class LexicalReranker:
    """Scores query/content token overlap. Deterministic and measurable."""

    def __init__(self) -> None:
        self.model_id = "lexical-overlap-v1"

    async def rerank(self, query: str, candidates: list[Candidate]) -> list[Candidate]:
        terms = set(query_terms(query))
        if not terms:
            for candidate in candidates:
                candidate.rerank_score = 0.0
            return candidates
        for candidate in candidates:
            tokens = set(match.lower() for match in _TOKEN_RE.findall(candidate.content))
            tokens.update(name.lower() for name in (candidate.symbol_name, candidate.path) if name)
            overlap = len(terms & tokens)
            score = overlap / math.sqrt(len(terms) * len(tokens)) if tokens else 0.0
            candidate.rerank_score = score
        return sorted(candidates, key=lambda item: item.rerank_score or 0.0, reverse=True)


def build_reranker() -> RerankProvider:
    return LexicalReranker()
