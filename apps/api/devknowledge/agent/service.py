"""Bounded multi-step investigation with controlled, read-only tool calls."""

from __future__ import annotations

import contextlib
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from devknowledge.agent.errors import BudgetExceeded, ToolNotAllowed
from devknowledge.agent.tools import execute_tool
from devknowledge.ai.answers import Answer, Claim, validate_answer
from devknowledge.ai.embeddings import EmbeddingProvider, build_embedding_provider
from devknowledge.ai.llm import build_llm_provider
from devknowledge.config import Settings
from devknowledge.models.code import CodeChunk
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


async def _evidence_candidates(
    session: AsyncSession,
    repository_id: uuid.UUID,
    evidence: list[dict[str, Any]],
    initial: list[Candidate],
) -> list[Candidate]:
    """Turn tool-gathered file/symbol evidence into citable chunks."""
    chunk_ids: set[uuid.UUID] = set()
    read_paths: list[str] = []
    symbol_names: list[str] = []

    for item in evidence:
        tool = item.get("tool")
        data = item.get("result") or {}
        if tool == "search_code":
            for hit in data.get("results", []):
                with contextlib.suppress(ValueError):
                    chunk_ids.add(uuid.UUID(str(hit.get("chunk_id", ""))))
        elif tool == "read_file" and data.get("path"):
            path = str(data["path"])
            if path not in read_paths:
                read_paths.append(path)
        elif tool == "find_symbol":
            for symbol in data.get("symbols", []):
                name = symbol.get("name")
                if name and name not in symbol_names:
                    symbol_names.append(str(name))

    conditions = [CodeChunk.repository_id == repository_id]
    filters = []
    if chunk_ids:
        filters.append(CodeChunk.id.in_(chunk_ids))
    if read_paths:
        filters.append(CodeChunk.file_path.in_(read_paths))
    if symbol_names:
        filters.append(CodeChunk.symbol_name.in_(symbol_names))
    if not filters:
        return initial[:12]
    conditions.append(or_(*filters))

    rows = (await session.execute(select(CodeChunk).where(*conditions).limit(60))).scalars().all()
    candidates_by_id: dict[uuid.UUID, Candidate] = {}
    for row in rows:
        candidates_by_id[row.id] = Candidate(
            chunk_id=row.id,
            path=row.file_path,
            symbol_name=row.symbol_name,
            symbol_type=row.symbol_type,
            start_line=row.start_line,
            end_line=row.end_line,
            content=row.content,
            imports=list(row.imports or []),
        )
    for candidate in initial:
        candidates_by_id.setdefault(candidate.chunk_id, candidate)

    # Explicit tool targets first (read_file / find_symbol), then initial retrieval,
    # then any remaining candidates. Documentation chunks rank below source code.
    ordered: list[Candidate] = []
    seen: set[uuid.UUID] = set()

    def add(predicate: Callable[[Candidate], bool]) -> None:
        for candidate in candidates_by_id.values():
            if candidate.chunk_id not in seen and predicate(candidate):
                seen.add(candidate.chunk_id)
                ordered.append(candidate)

    def is_doc(candidate: Candidate) -> bool:
        return candidate.path.lower().endswith(("readme.md", ".md", "openapi.yaml", ".yaml", ".yml"))

    initial_ids = {x.chunk_id for x in initial}
    add(lambda c: c.path in read_paths and not is_doc(c))
    add(lambda c: c.symbol_name in symbol_names and not is_doc(c))
    add(lambda c: c.chunk_id in initial_ids and not is_doc(c))
    add(lambda c: not is_doc(c))
    # Only fall back to docs/specs if implementation evidence is scarce.
    if len(ordered) < 3:
        add(is_doc)
    return ordered[:12]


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

        candidates = await _evidence_candidates(session, repository_id, investigation.evidence, initial.candidates)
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
