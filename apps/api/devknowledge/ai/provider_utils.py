"""Shared helpers for Google GenAI providers."""

from __future__ import annotations

import re


def google_retry_delay(error: object) -> float | None:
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
