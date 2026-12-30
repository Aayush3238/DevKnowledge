"""LLM provider abstraction with a deterministic offline implementation for tests."""

from __future__ import annotations

import asyncio
import json
from typing import Protocol, runtime_checkable

from devknowledge.ai.answers import Answer, Claim
from devknowledge.ai.provider_utils import google_retry_delay
from devknowledge.config import Settings
from devknowledge.retrieval.types import Candidate
from devknowledge.shared.logging import get_logger

SYSTEM_PROMPT = (
    "You answer questions about a software repository using only the provided source context.\n"
    "Every factual claim about source code MUST cite one of the provided chunk_ids "
    "with its path and line range.\n"
    "If the context is insufficient, emit a claim with kind 'unknown'. "
    "Never invent files, functions, or paths.\n"
    "Return JSON with a 'claims' array; each claim has kind, text and citations "
    "(chunk_id, path, start_line, end_line). "
    "Prefer implementation source files over READMEs or API specs when explaining behavior."
)


@runtime_checkable
class LLMProvider(Protocol):
    model_id: str

    async def generate(
        self,
        question: str,
        candidates: list[Candidate],
        history: list[dict[str, str]] | None = None,
    ) -> Answer: ...


class DeterministicLLMProvider:
    """Produces grounded claims directly from retrieved chunks; no network calls."""

    def __init__(self) -> None:
        self.model_id = "deterministic-grounded-v1"

    async def generate(
        self,
        question: str,
        candidates: list[Candidate],
        history: list[dict[str, str]] | None = None,
    ) -> Answer:
        if not candidates:
            return Answer(
                content="I could not verify an answer from the indexed source code.",
                claims=[Claim(kind="unknown", text="I could not verify an answer from the indexed source code.")],
                citations=[],
                token_usage={"prompt_tokens": 0, "completion_tokens": 0},
            )
        claims: list[Claim] = []
        for candidate in candidates[:3]:
            excerpt = candidate.content.strip().replace("\n", " ")[:240]
            claims.append(
                Claim(
                    kind="source",
                    text=f"In {candidate.path} lines {candidate.start_line}-{candidate.end_line}: {excerpt}",
                    citations=[candidate.citation],
                )
            )
        content = "\n\n".join(claim.text for claim in claims)
        return Answer(
            content=content,
            claims=claims,
            citations=[citation for claim in claims for citation in claim.citations],
            token_usage={"prompt_tokens": 0, "completion_tokens": len(content) // 4},
        )


class GeminiLLMProvider:
    def __init__(self, settings: Settings) -> None:
        if not settings.gemini_api_key:
            raise ValueError("GEMINI_API_KEY is required for the Gemini LLM provider")
        from google import genai

        self._client = genai.Client(api_key=settings.gemini_api_key)
        self.model_id = settings.gemini_model

    async def generate(
        self,
        question: str,
        candidates: list[Candidate],
        history: list[dict[str, str]] | None = None,
    ) -> Answer:
        context = "\n\n".join(
            f"chunk_id={candidate.chunk_id}\n{candidate.path}:{candidate.start_line}-{candidate.end_line}\n"
            f"{candidate.content}"
            for candidate in candidates
        )
        prompt = f"Previous messages: {json.dumps(history or [])}\n\nQuestion: {question}\n\nSource context:\n{context}"
        from google.genai import errors as genai_errors
        from google.genai import types

        config = types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
        )
        try:
            for attempt in range(8):
                try:
                    response = await self._client.aio.models.generate_content(
                        model=self.model_id,
                        contents=prompt,
                        config=config,
                    )
                    break
                except genai_errors.ClientError as exc:
                    if getattr(exc, "status_code", None) != 429 or attempt == 7:
                        raise
                    delay = google_retry_delay(exc) or float(5 * (attempt + 1))
                    await asyncio.sleep(delay)
            payload = json.loads(response.text or "{}")
        except Exception as exc:  # noqa: BLE001 - degrade to grounded deterministic answer
            get_logger(__name__).warning(
                "Gemini generation unavailable; using grounded fallback",
                extra={"error_type": type(exc).__name__},
            )
            return await DeterministicLLMProvider().generate(question, candidates, history)
        claims = [
            Claim(
                kind=str(item.get("kind", "unknown")),
                text=str(item.get("text", "")),
                citations=[dict(citation) for citation in item.get("citations", [])],
            )
            for item in payload.get("claims", [])
        ]
        usage = getattr(response, "usage_metadata", None)
        return Answer(
            content="\n\n".join(claim.text for claim in claims),
            claims=claims,
            citations=[citation for claim in claims for citation in claim.citations],
            token_usage={
                "prompt_tokens": getattr(usage, "prompt_token_count", 0),
                "completion_tokens": getattr(usage, "candidates_token_count", 0),
            },
        )


def build_llm_provider(settings: Settings, override: LLMProvider | None = None) -> LLMProvider:
    if override is not None:
        return override
    if settings.llm_provider == "gemini" and settings.gemini_api_key:
        return GeminiLLMProvider(settings)
    return DeterministicLLMProvider()
