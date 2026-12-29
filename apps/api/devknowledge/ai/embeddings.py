"""Embedding provider abstraction with a deterministic offline fallback."""

from __future__ import annotations

import asyncio
import hashlib
import math
import re
from typing import Any, Protocol, cast, runtime_checkable

from devknowledge.config import Settings


@runtime_checkable
class EmbeddingProvider(Protocol):
    model_id: str
    dimension: int

    async def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    async def embed_query(self, text: str) -> list[float]: ...


class DeterministicEmbeddingProvider:
    """Offline, deterministic provider used by tests and as a safe fallback.

    It is not semantically meaningful; it exists so the pipeline is fully testable
    without a paid API key. Production selects Gemini when a key is configured.
    """

    def __init__(self, dimension: int = 768) -> None:
        self.dimension = dimension
        self.model_id = "deterministic-local-v1"

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(text) for text in texts]

    async def embed_query(self, text: str) -> list[float]:
        return self._vector(text)

    def _vector(self, text: str) -> list[float]:
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        raw = [(digest[i % len(digest)] - 127.5) / 127.5 for i in range(self.dimension)]
        norm = math.sqrt(sum(value * value for value in raw)) or 1.0
        return [value / norm for value in raw]


class GeminiEmbeddingProvider:
    def __init__(self, settings: Settings) -> None:
        if not settings.gemini_api_key:
            raise ValueError("GEMINI_API_KEY is required for the Gemini embedding provider")
        from google import genai

        self._client = genai.Client(api_key=settings.gemini_api_key)
        self.model_id = settings.gemini_embedding_model
        self.dimension = settings.embedding_dimension

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        config = {
            "task_type": "RETRIEVAL_DOCUMENT",
            "output_dimensionality": self.dimension,
        }
        return await self._embed(texts, config)

    async def embed_query(self, text: str) -> list[float]:
        config = {"task_type": "RETRIEVAL_QUERY", "output_dimensionality": self.dimension}
        vectors = await self._embed([text], config)
        return vectors[0]

    @staticmethod
    def _retry_delay(error: object) -> float | None:
        """Read Google's retryDelay (e.g. '11s') from a 429 RESOURCE_EXHAUSTED body."""
        payload = getattr(error, "response_json", None)
        if not isinstance(payload, dict):
            return None
        for detail in payload.get("error", {}).get("details", []):
            delay = detail.get("retryDelay") if isinstance(detail, dict) else None
            if isinstance(delay, str):
                match = re.match(r"^([\d.]+)s$", delay)
                if match:
                    return min(float(match.group(1)) + 1.0, 90.0)
        return None

    async def _embed(self, texts: list[str], config: dict[str, object]) -> list[list[float]]:
        if not texts:
            return []
        from google.genai import errors as genai_errors

        # Free-tier Gemini quotas are per minute (requests and tokens); honor retryDelay.
        for attempt in range(12):
            try:
                response = await self._client.aio.models.embed_content(
                    model=self.model_id, contents=texts, config=cast(Any, config)
                )
                break
            except genai_errors.ClientError as exc:
                if getattr(exc, "status_code", None) != 429 or attempt == 11:
                    raise
                delay = self._retry_delay(exc) or float(5 * (attempt + 1))
                await asyncio.sleep(delay)
        embeddings = response.embeddings or []
        if len(embeddings) != len(texts):
            raise RuntimeError("Embedding provider returned an unexpected number of vectors")
        vectors = [[float(value) for value in (item.values or [])] for item in embeddings]
        if any(len(vector) != self.dimension for vector in vectors):
            raise RuntimeError("Embedding provider returned an unexpected vector dimension")
        return vectors


def build_embedding_provider(settings: Settings, override: EmbeddingProvider | None = None) -> EmbeddingProvider:
    if override is not None:
        return override
    if settings.embedding_provider == "gemini" and settings.gemini_api_key:
        return GeminiEmbeddingProvider(settings)
    return DeterministicEmbeddingProvider(settings.embedding_dimension)
