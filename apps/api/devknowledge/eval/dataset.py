"""Small, hand-annotated evaluation set over the fixture repository."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EvalCase:
    query: str
    expected_files: tuple[str, ...]
    expected_symbols: tuple[str, ...]
    category: str
    difficulty: str = "medium"
    unanswerable: bool = False


EVAL_CASES: tuple[EvalCase, ...] = (
    EvalCase(
        query="top_level function in app.py",
        expected_files=("src/app.py",),
        expected_symbols=("top_level",),
        category="symbol_search",
    ),
    EvalCase(
        query="Service class and its methods",
        expected_files=("src/app.py",),
        expected_symbols=("Service", "run"),
        category="architecture",
    ),
    EvalCase(
        query="How does the payment gateway retry failed charges?",
        expected_files=(),
        expected_symbols=(),
        category="unanswerable",
        difficulty="hard",
        unanswerable=True,
    ),
)

STRATEGIES: tuple[dict[str, object], ...] = (
    {"name": "keyword", "mode": "keyword", "rerank": False},
    {"name": "vector", "mode": "semantic", "rerank": False},
    {"name": "hybrid", "mode": "hybrid", "rerank": False},
    {"name": "hybrid_rerank", "mode": "hybrid", "rerank": True},
)
