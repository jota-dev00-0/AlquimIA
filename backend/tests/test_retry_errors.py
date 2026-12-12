import asyncio
import json

import pytest
from httpx import ASGITransport, AsyncClient
from langchain_core.messages import AIMessageChunk

from src.agent import retry
from src.main import create_app
from src.routes import chat as chat_route

TOKEN = "test-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


class RateLimitError(Exception):
    status_code = 429


def parse_sse(text: str):
    events = []
    for block in text.split("\n\n"):
        block = block.strip()
        if not block or block.startswith(":"):
            continue
        event = None
        data = None
        for line in block.splitlines():
            if line.startswith("event:"):
                event = line[len("event:"):].strip()
            elif line.startswith("data:"):
                data = line[len("data:"):].strip()
        if event is not None:
            events.append((event, json.loads(data) if data else None))
    return events


async def _collect(agen):
    return [item async for item in agen]


async def test_retry_and_error_mapping():
    # 429 before any token -> 3 retries with 2/4/8s + jitter, then error.
    delays = []
    attempts = []

    async def fake_sleep(value):
        delays.append(value)

    async def always_429(attempt):
        attempts.append(attempt)
        raise RateLimitError("429")
        yield  # pragma: no cover - makes this an async generator

    events = await _collect(
        retry.stream_with_retry(always_429, sleep=fake_sleep, rng=lambda: 0.5)
    )
    assert attempts == [0, 1, 2, 3]
    assert delays == [2.5, 4.5, 8.5]
    assert events == [
        (
            "error",
            {
                "code": "model_rate_limited",
                "message": "O limite do modelo foi atingido. Tente de novo em instantes.",
            },
        )
    ]

    # 429 after a token -> no retry.
    delays2 = []
    attempts2 = []

    async def after_token(attempt):
        attempts2.append(attempt)
        yield ("token", "oi")
        raise RateLimitError("429")

    async def fake_sleep2(value):
        delays2.append(value)

    events = await _collect(
        retry.stream_with_retry(after_token, sleep=fake_sleep2, rng=lambda: 0.5)
    )
    assert attempts2 == [0]
    assert delays2 == []
    assert [e[0] for e in events] == ["token", "error"]
    assert events[-1][1]["code"] == "model_rate_limited"

    # Timeout -> timeout code.
    async def times_out(attempt):
        raise asyncio.TimeoutError()
        yield  # pragma: no cover

    events = await _collect(
        retry.stream_with_retry(times_out, sleep=fake_sleep2, rng=lambda: 0.5)
    )
    assert events == [
        ("error", {"code": "timeout", "message": "A resposta demorou demais. Tente de novo."})
    ]

    # Generic exception -> internal code.
    async def crashes(attempt):
        raise ValueError("boom")
        yield  # pragma: no cover

    events = await _collect(
        retry.stream_with_retry(crashes, sleep=fake_sleep2, rng=lambda: 0.5)
    )
    assert events == [
        ("error", {"code": "internal", "message": "Algo deu errado. Tente de novo."})
    ]


def install_fakes(monkeypatch):
    log = []

    async def create_conversation(title, channel="pwa"):
        return {"id": "conv-err", "title": title}

    async def get_conversation(conversation_id):
        return {"id": conversation_id, "title": "t"}

    async def create_message(conversation_id, role, content, sources=None):
        log.append(("create_message", role, content, sources))
        return {"id": f"msg-{role}"}

    async def touch_conversation(conversation_id):
        log.append(("touch", conversation_id))

    monkeypatch.setattr(chat_route.repositories, "create_conversation", create_conversation)
    monkeypatch.setattr(chat_route.repositories, "get_conversation", get_conversation)
    monkeypatch.setattr(chat_route.repositories, "create_message", create_message)
    monkeypatch.setattr(chat_route.repositories, "touch_conversation", touch_conversation)
    return log


def install_graph(monkeypatch, graph):
    monkeypatch.setattr(chat_route.agent_graph, "get_graph", lambda: graph)


async def _post(app, payload):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post("/api/chat", json=payload, headers=AUTH)


class RaisingGraph:
    def __init__(self, exc, emit_token=False):
        self.exc = exc
        self.emit_token = emit_token

    async def astream(self, turn_input, config, stream_mode="messages"):
        if self.emit_token:
            yield (AIMessageChunk(content="parcial"), {"langgraph_node": "agent"})
        raise self.exc


async def test_chat_rate_limit_after_token_maps_error(monkeypatch):
    log = install_fakes(monkeypatch)
    install_graph(monkeypatch, RaisingGraph(RateLimitError("429"), emit_token=True))
    app = create_app()

    resp = await _post(app, {"conversation_id": None, "message": "oi"})
    assert resp.status_code == 200
    events = parse_sse(resp.text)
    names = [name for name, _ in events]
    assert names[0] == "conversation"
    assert "token" in names
    assert names[-1] == "error"
    assert "done" not in names
    error = events[-1][1]
    assert error["code"] == "model_rate_limited"
    # Partial assistant response is not persisted.
    assert not any(e[0] == "create_message" and e[1] == "assistant" for e in log)


async def test_chat_timeout_and_internal_errors(monkeypatch):
    log = install_fakes(monkeypatch)
    install_graph(monkeypatch, RaisingGraph(asyncio.TimeoutError()))
    app = create_app()
    resp = await _post(app, {"conversation_id": None, "message": "oi"})
    events = parse_sse(resp.text)
    assert events[-1][0] == "error"
    assert events[-1][1]["code"] == "timeout"
    assert "done" not in [name for name, _ in events]

    log2 = install_fakes(monkeypatch)
    install_graph(monkeypatch, RaisingGraph(ValueError("boom")))
    resp = await _post(app, {"conversation_id": None, "message": "oi"})
    events = parse_sse(resp.text)
    assert events[-1] == ("error", {"code": "internal", "message": "Algo deu errado. Tente de novo."})
    assert not any(e[0] == "create_message" and e[1] == "assistant" for e in log2)
