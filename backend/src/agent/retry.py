"""Retry/error mapping helpers for model streaming.

Retries 429s before the first token for the same selected model. Cross-model
fallback is handled by the chat route.
"""

import asyncio
import random

from .models import ModelSelectionError

RETRY_DELAYS = (2.0, 4.0, 8.0)
JITTER_MAX = 1.0
MAX_RETRIES = len(RETRY_DELAYS)

RATE_LIMITED = "model_rate_limited"
TIMEOUT = "timeout"
INTERNAL = "internal"
MODEL_NOT_FOUND = "model_not_found"
PROVIDER_NOT_CONFIGURED = "provider_not_configured"
MODEL_UNAVAILABLE = "model_unavailable"

ERROR_MESSAGES = {
    RATE_LIMITED: "O limite do modelo foi atingido. Tente de novo em instantes.",
    TIMEOUT: "A resposta demorou demais. Tente de novo.",
    INTERNAL: "Algo deu errado. Tente de novo.",
    MODEL_NOT_FOUND: "O modelo selecionado não está disponível. Escolha outro modelo.",
    PROVIDER_NOT_CONFIGURED: "A chave deste provedor não está configurada.",
    MODEL_UNAVAILABLE: "Nenhum modelo disponível no momento. Tente de novo em instantes.",
}


def is_rate_limit_error(exc: BaseException) -> bool:
    status = getattr(exc, "status_code", None)
    if status == 429:
        return True
    response = getattr(exc, "response", None)
    if response is not None and getattr(response, "status_code", None) == 429:
        return True
    text = str(exc).lower()
    return "429" in text or "rate limit" in text or "resource_exhausted" in text


def is_not_found_error(exc: BaseException) -> bool:
    status = getattr(exc, "status_code", None)
    if status == 404:
        return True
    response = getattr(exc, "response", None)
    if response is not None and getattr(response, "status_code", None) == 404:
        return True
    text = str(exc).lower()
    return "404" in text or "not found" in text or "not_found" in text


def is_server_error(exc: BaseException) -> bool:
    status = getattr(exc, "status_code", None)
    if isinstance(status, int) and status >= 500:
        return True
    response = getattr(exc, "response", None)
    if response is not None:
        status = getattr(response, "status_code", None)
        if isinstance(status, int) and status >= 500:
            return True
    text = str(exc).lower()
    return " 5" in f" {text}" or "internal server error" in text


def is_timeout_error(exc: BaseException) -> bool:
    return isinstance(exc, (TimeoutError, asyncio.TimeoutError))


def is_provider_not_configured_error(exc: BaseException) -> bool:
    if isinstance(exc, ModelSelectionError):
        return exc.code == PROVIDER_NOT_CONFIGURED
    text = str(exc).lower()
    return "api key" in text and ("groq" in text or "provider" in text)


def is_pre_first_token_fallback_error(exc: BaseException) -> bool:
    return (
        is_timeout_error(exc)
        or is_rate_limit_error(exc)
        or is_not_found_error(exc)
        or is_server_error(exc)
        or is_provider_not_configured_error(exc)
    )


def compute_delay(attempt: int, rng=random.random) -> float:
    return RETRY_DELAYS[attempt] + rng() * JITTER_MAX


def map_exception(exc: BaseException) -> tuple[str, str]:
    if isinstance(exc, ModelSelectionError):
        code = exc.code if exc.code in ERROR_MESSAGES else INTERNAL
        return code, ERROR_MESSAGES[code]
    if is_provider_not_configured_error(exc):
        return PROVIDER_NOT_CONFIGURED, ERROR_MESSAGES[PROVIDER_NOT_CONFIGURED]
    if is_not_found_error(exc):
        return MODEL_NOT_FOUND, ERROR_MESSAGES[MODEL_NOT_FOUND]
    if is_rate_limit_error(exc):
        return RATE_LIMITED, ERROR_MESSAGES[RATE_LIMITED]
    if is_timeout_error(exc):
        return TIMEOUT, ERROR_MESSAGES[TIMEOUT]
    return INTERNAL, ERROR_MESSAGES[INTERNAL]


async def stream_with_retry(open_stream, sleep=None, rng=None):
    """Stream events while retrying 429s that happen before the first token.

    ``open_stream(attempt)`` must return an async iterator of ``(kind, value)``
    tuples where kind is ``"token"``, ``"sources"`` or ``"error"``. Retries use
    ``open_stream(attempt + 1)`` so the caller can resume from the checkpoint
    instead of re-adding the user message. Once a non-empty token was yielded in
    the current attempt, a 429 is reported without retrying. Exhausted retries
    and other exceptions produce a single ``("error", {...})`` event.
    """
    sleep = sleep or asyncio.sleep
    rng = rng or random.random
    attempt = 0
    while True:
        emitted_token = False
        try:
            async for item in open_stream(attempt):
                if item[0] == "token" and item[1]:
                    emitted_token = True
                yield item
            return
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - mapped to a contract error event
            if (
                is_rate_limit_error(exc)
                and not emitted_token
                and attempt < MAX_RETRIES
            ):
                await sleep(compute_delay(attempt, rng))
                attempt += 1
                continue
            code, message = map_exception(exc)
            yield ("error", {"code": code, "message": message})
            return
