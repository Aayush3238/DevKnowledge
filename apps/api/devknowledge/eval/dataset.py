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

EVENTRELAY_CASES: tuple[EvalCase, ...] = (
    EvalCase(
        query="Where is authentication implemented?",
        expected_files=("EventRelay-main/api/src/middleware/auth.js",),
        expected_symbols=("requireJwt", "requireApiKey"),
        category="architecture",
    ),
    EvalCase(
        query="Where is the database connection pool created?",
        expected_files=("EventRelay-main/api/src/db/pool.js",),
        expected_symbols=(),
        category="symbol_search",
    ),
    EvalCase(
        query="How are event delivery endpoints registered?",
        expected_files=("EventRelay-main/api/src/routes/events.js", "EventRelay-main/api/src/routes/deliveries.js"),
        expected_symbols=(),
        category="api_discovery",
    ),
    EvalCase(
        query="Which files are affected if requireJwt in auth.js changes?",
        expected_files=("EventRelay-main/api/src/middleware/auth.js",),
        expected_symbols=("requireJwt",),
        category="impact_analysis",
    ),
    EvalCase(
        query="What is the Kubernetes deployment manifest for the billing service?",
        expected_files=(),
        expected_symbols=(),
        category="unanswerable",
        difficulty="hard",
        unanswerable=True,
    ),
)

EVAL_CASES_BY_REPO: dict[str, tuple[EvalCase, ...]] = {
    "eventrelay": EVENTRELAY_CASES,
}

STRATEGIES: tuple[dict[str, object], ...] = (
    {"name": "keyword", "mode": "keyword", "rerank": False},
    {"name": "vector", "mode": "semantic", "rerank": False},
    {"name": "hybrid", "mode": "hybrid", "rerank": False},
    {"name": "hybrid_rerank", "mode": "hybrid", "rerank": True},
)
