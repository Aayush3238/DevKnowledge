"""Token-budgeted context construction with source headers and deduplication."""

from __future__ import annotations

from devknowledge.config import Settings
from devknowledge.retrieval.types import Candidate


def build_context(candidates: list[Candidate], settings: Settings, budget_tokens: int = 6000) -> tuple[str, int]:
    parts: list[str] = []
    used = 0
    seen: set[tuple[str, str, int, int]] = set()
    for candidate in candidates:
        key = (candidate.path, candidate.symbol_name or "", candidate.start_line, candidate.end_line)
        if key in seen:
            continue
        seen.add(key)
        header = f"### {candidate.path}:{candidate.start_line}-{candidate.end_line}"
        if candidate.symbol_name:
            header += f" — {candidate.symbol_name} ({candidate.symbol_type or 'symbol'})"
        block = f"{header}\n{candidate.content}\n"
        tokens = max(1, len(block) // 4)
        if used + tokens > budget_tokens:
            continue
        parts.append(block)
        used += tokens
    return "\n".join(parts), used
