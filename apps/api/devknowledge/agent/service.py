"""Bounded multi-step investigation with controlled, read-only tool calls."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from devknowledge.agent.errors import BudgetExceeded, ToolNotAllowed
from devknowledge.agent.tools import execute_tool
from devknowledge.ai.answers import Answer, Claim, validate_answer
from devknowledge.ai.embeddings import EmbeddingProvider, build_embedding_provider
from devknowledge.ai.llm import build_llm_provider
from devknowledge.config import Settings
from devknowledge.retrieval import service as retrieval_service
from devknowledge.retrieval.service import retrieve
from devknowledge.retrieval.types import Candidate

MAX_STEPS = 6
MAX_TOOL_CALLS = 12
TIME_BUDGET_SECONDS = 30


@dataclass
class Investigation:
    question: str
    steps: list[dict[str, Any]] = field(default_factory=list)
    evidence: list[dict[str, Any]] = field(default_factory=list)
    answer: Answer | None = None
    unresolved: list[str] = field(default_factory=list)
    fallback: bool = False
    budget: dict[str, int] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "question": self.question,
            "steps": self.steps,
            "evidence": self.evidence,
            "answer": self.answer.as_dict() if self.answer else None,
            "unresolved": self.unresolved,
            "fallback": self.fallback,
            "budget": self.budget,
        }


def _plan(question: str, candidates: list[Candidate]) -> list[tuple[str, dict[str, Any]]]:
    lowered = question.lower()
    plan: list[tuple[str, dict[str, Any]]] = [("search_code", {"query": question, "top_k": 5})]
    if candidates:
        top = candidates[0]
        plan.append(("read_file", {"path": top.path, "start_line": top.start_line, "end_line": top.end_line + 20}))
    if (
        any(word in lowered for word in ("flow", "happens", "trace", "when", "login", "payment"))
        and candidates
        and candidates[0].symbol_name
    ):
        plan.append(("find_symbol", {"name": candidates[0].symbol_name}))
    if any(word in lowered for word in ("depend", "impact", "affect", "relationship")):
        plan.append(("inspect_dependencies", {"depth": 2}))
    if any(word in lowered for word in ("endpoint", "api", "route")):
        plan.append(("list_routes", {}))
    return plan[:MAX_STEPS]


async def _fallback_rag(
    session: AsyncSession,
    repository_id: uuid.UUID,
    question: str,
    settings: Settings,
    embeddings: EmbeddingProvider,
) -> Answer:
    result = await retrieval_service.retrieve(
        session,
        repository_id=repository_id,
        query=question,
        settings=settings,
        provider=embeddings,
        mode="hybrid",
        top_k=8,
    )
    llm = build_llm_provider(settings)
    return validate_answer(await llm.generate(question, result.candidates), result.candidates)


async def investigate(
    session: AsyncSession,
    *,
    repository_id: uuid.UUID,
    question: str,
    settings: Settings,
    embeddings: EmbeddingProvider | None = None,
) -> Investigation:
    started = time.perf_counter()
    embeddings = embeddings or build_embedding_provider(settings)
    investigation = Investigation(question=question)
    tool_calls = 0

    try:
        initial = await retrieve(
            session,
            repository_id=repository_id,
            query=question,
            settings=settings,
            provider=embeddings,
            mode="hybrid",
            top_k=5,
        )
        candidates = initial.candidates
        for index, (name, args) in enumerate(_plan(question, candidates), start=1):
            if index > MAX_STEPS or tool_calls >= MAX_TOOL_CALLS:
                raise BudgetExceeded()
            if time.perf_counter() - started > TIME_BUDGET_SECONDS:
                raise BudgetExceeded()
            result = await execute_tool(
                name,
                args,
                session,
                repository_id=repository_id,
                settings=settings,
                embeddings=embeddings,
            )
            tool_calls += 1
            investigation.steps.append({"n": index, "tool": name, "input": args})
            investigation.evidence.append({"tool": name, "result": result["data"]})

        llm = build_llm_provider(settings)
        investigation.answer = validate_answer(await llm.generate(question, candidates), candidates)
        if not investigation.answer.claims:
            investigation.answer = Answer(
                content="I could not verify an answer from the indexed source code.",
                claims=[Claim(kind="unknown", text="I could not verify an answer from the indexed source code.")],
                citations=[],
                token_usage={},
            )
        if not candidates:
            investigation.unresolved.append("No relevant source chunks were retrieved.")
    except (BudgetExceeded, ToolNotAllowed, ValueError, TimeoutError) as exc:
        investigation.fallback = True
        investigation.unresolved.append(f"Agent stopped: {type(exc).__name__}")
        investigation.answer = await _fallback_rag(session, repository_id, question, settings, embeddings)

    investigation.budget = {
        "steps": len(investigation.steps),
        "max_steps": MAX_STEPS,
        "tool_calls": tool_calls,
        "max_tool_calls": MAX_TOOL_CALLS,
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
    }
    return investigation
