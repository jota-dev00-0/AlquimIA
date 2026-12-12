"""Retry helpers for Gemini 429 (rate limit) responses.

Waits are 2s, 4s and 8s with 0-1s jitter. Retries only happen before the first
token of a turn is emitted; see ``routes/chat.py`` for the streaming integration.
"""

import random

RETRY_DELAYS = (2.0, 4.0, 8.0)
JITTER_MAX = 1.0
MAX_RETRIES = len(RETRY_DELAYS)


def is_rate_limit_error(exc: BaseException) -> bool:
    status = getattr(exc, "status_code", None)
    if status == 429:
        return True
    response = getattr(exc, "response", None)
    if response is not None and getattr(response, "status_code", None) == 429:
        return True
    text = str(exc).lower()
    return "429" in text or "rate limit" in text or "resource_exhausted" in text


def compute_delay(attempt: int, rng=random.random) -> float:
    return RETRY_DELAYS[attempt] + rng() * JITTER_MAX
