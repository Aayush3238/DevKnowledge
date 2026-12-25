"""Retrieval and generation metrics. All values are computed from measured outputs."""

from __future__ import annotations

import uuid


def precision_at_k(retrieved: list[uuid.UUID], relevant: set[uuid.UUID], k: int) -> float:
    if k <= 0:
        return 0.0
    top = retrieved[:k]
    return sum(1 for item in top if item in relevant) / k


def recall_at_k(retrieved: list[uuid.UUID], relevant: set[uuid.UUID], k: int) -> float:
    if not relevant:
        return 0.0
    top = retrieved[:k]
    return sum(1 for item in top if item in relevant) / len(relevant)


def reciprocal_rank(retrieved: list[uuid.UUID], relevant: set[uuid.UUID]) -> float:
    for index, item in enumerate(retrieved, start=1):
        if item in relevant:
            return 1.0 / index
    return 0.0


def citation_correctness(claims: list[dict[str, object]], retrieved: set[uuid.UUID]) -> float:
    source_claims = [claim for claim in claims if claim.get("kind") == "source"]
    if not source_claims:
        return 1.0
    valid = 0
    allowed = {str(value) for value in retrieved}
    for claim in source_claims:
        citations = claim.get("citations")
        if not isinstance(citations, list) or not citations:
            continue
        if all(isinstance(item, dict) and str(item.get("chunk_id")) in allowed for item in citations):
            valid += 1
    return valid / len(source_claims)


def context_relevance(retrieved: list[uuid.UUID], relevant: set[uuid.UUID]) -> float:
    if not retrieved:
        return 0.0
    return sum(1 for item in retrieved if item in relevant) / len(retrieved)
