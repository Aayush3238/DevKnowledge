"""LLM provider fallback tests."""

from __future__ import annotations

import uuid

from devknowledge.ai.llm import GeminiLLMProvider
from devknowledge.config import Settings
from devknowledge.retrieval.types import Candidate


async def test_gemini_failure_degrades_to_grounded_fallback() -> None:
    provider = GeminiLLMProvider(Settings(environment="test", gemini_api_key="dummy"))

    async def fail(*_args, **_kwargs):
        raise RuntimeError("model unavailable")

    provider._client.aio.models.generate_content = fail  # type: ignore[method-assign]
    candidate = Candidate(
        chunk_id=uuid.uuid4(),
        path="src/app.py",
        symbol_name="connect",
        symbol_type="function",
        start_line=4,
        end_line=9,
        content="def connect(): return create_pool()",
        imports=[],
    )
    answer = await provider.generate("Where is connect defined?", [candidate])
    assert answer.claims[0].kind == "source"
    assert answer.citations[0]["path"] == "src/app.py"
