"""Embedding provider retry-delay parsing."""

from __future__ import annotations

from devknowledge.ai.embeddings import GeminiEmbeddingProvider


def test_retry_delay_reads_google_rate_limit_response() -> None:
    class FakeError:
        response_json = {
            "error": {
                "code": 429,
                "details": [{"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "11s"}],
            }
        }

    assert GeminiEmbeddingProvider._retry_delay(FakeError()) == 12.0
    assert GeminiEmbeddingProvider._retry_delay(object()) is None
