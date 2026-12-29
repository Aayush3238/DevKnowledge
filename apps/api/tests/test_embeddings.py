"""Embedding provider retry-delay parsing."""

from __future__ import annotations

from devknowledge.ai.provider_utils import google_retry_delay


def test_retry_delay_reads_google_rate_limit_response() -> None:
    class FakeError:
        response_json = {
            "error": {
                "code": 429,
                "details": [{"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "11s"}],
            }
        }

    assert google_retry_delay(FakeError()) == 12.0
    assert google_retry_delay(object()) is None
