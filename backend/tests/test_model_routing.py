import asyncio
import json

import pytest
from httpx import ASGITransport, AsyncClient
from langchain_core.messages import AIMessageChunk

from src.agent import models
from src.main import create_app
from src.routes import chat as chat_route

TOKEN = "test-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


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


class FakeGraph:
    def __init__(self, behavior):
        self.behavior = behavior
        self.calls = []

    async def astream(self, turn_input, config, stream_mode="messages"):
        self.calls.append((turn_input, config, stream_mode))
        async for item in self.behavior(turn_input, config, stream_mode):
            yield item


def install_repo_fakes(monkeypatch):
    log = []

    async def create_conversation(title, channel="pwa"):
        return {"id": "conv-new", "title": title}

    async def get_conversation(conversation_id):
        return {"id": conversation_id, "title": "t"} if conversation_id == "conv-existing" else None

    async def create_message(conversation_id, role, content, sources=None):
        log.append((role, content))
        return {"id": f"msg-{role}"}

    async def touch_conversation(conversation_id):
        return None

    monkeypatch.setattr(chat_route.repositories, "create_conversation", create_conversation)
    monkeypatch.setattr(chat_route.repositories, "get_conversation", get_conversation)
    monkeypatch.setattr(chat_route.repositories, "create_message", create_message)
    monkeypatch.setattr(chat_route.repositories, "touch_conversation", touch_conversation)
    return log


async def _post(app, payload, headers=None):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post("/api/chat", json=payload, headers=AUTH if headers is None else headers)


def token_stream(text="ok"):
    async def behavior(turn_input, config, stream_mode):
        yield (AIMessageChunk(content=text), {"langgraph_node": "agent"})
    return behavior


async def test_chat_rejects_invalid_model_and_missing_groq_key(monkeypatch):
    install_repo_fakes(monkeypatch)
    seen = {}

    def fake_get_graph(spec=None):
        seen["spec"] = spec
        return FakeGraph(token_stream())
    monkeypatch.setattr(chat_route.agent_graph, "get_graph", fake_get_graph)
    app = create_app()

    resp = await _post(app, {"message": "oi", "provider": "google", "model": "gemini-flash-3.8"})
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "invalid_model"
    assert "spec" not in seen

    # missing groq key when selected explicitly
    monkeypatch.setattr(models.settings, "GROQ_API_KEY", "")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    resp = await _post(app, {"message": "oi", "provider": "groq", "model": "openai/gpt-oss-20b"})
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "provider_not_configured"
    assert "spec" not in seen or seen["spec"] is None


async def test_chat_fallback_before_first_token(monkeypatch):
    monkeypatch.setattr(chat_route, "FIRST_TOKEN_TIMEOUT_SECONDS", 0.01)
    monkeypatch.setattr(models.settings, "GROQ_API_KEY", "gsk")
    monkeypatch.setenv("GROQ_API_KEY", "gsk")

    async def ok_stream(turn_input, config, stream_mode):
        yield (AIMessageChunk(content="fallback-ok"), {"langgraph_node": "agent"})

    async def slow_then_never(turn_input, config, stream_mode):
        await asyncio.sleep(0.05)
        if False:
            yield None

    class RateLimitError(Exception):
        status_code = 429

    class ServerError(Exception):
        status_code = 503

    async def raise_429(turn_input, config, stream_mode):
        raise RateLimitError("429")
        yield  # pragma: no cover

    async def raise_500(turn_input, config, stream_mode):
        raise ServerError("503")
        yield  # pragma: no cover

    # 1) timeout before first token -> fallback to next model in approved order (max 2)
    install_repo_fakes(monkeypatch)
    calls = []

    def graph_timeout(spec=None):
        calls.append((getattr(spec, "provider", None), getattr(spec, "model", None)))
        if spec and spec.model == "gemini-3.6-flash":
            return FakeGraph(slow_then_never)
        return FakeGraph(ok_stream)

    monkeypatch.setattr(chat_route.agent_graph, "get_graph", graph_timeout)
    app = create_app()
    resp = await _post(app, {"message": "oi", "provider": "google", "model": "gemini-3.6-flash"})
    assert resp.status_code == 200
    events = parse_sse(resp.text)
    assert "".join(d["text"] for n, d in events if n == "token") == "fallback-ok"
    assert [n for n, _ in events][-1] == "done"
    assert calls == [("google", "gemini-3.6-flash"), ("google", "gemini-3.1-flash-lite")]

    # 2) 429 before first token -> fallback
    install_repo_fakes(monkeypatch)
    calls = []

    def graph_429(spec=None):
        calls.append((getattr(spec, "provider", None), getattr(spec, "model", None)))
        if spec and spec.model == "gemini-3.6-flash":
            return FakeGraph(raise_429)
        return FakeGraph(ok_stream)

    monkeypatch.setattr(chat_route.agent_graph, "get_graph", graph_429)
    app = create_app()
    resp = await _post(app, {"message": "oi", "provider": "google", "model": "gemini-3.6-flash"})
    events = parse_sse(resp.text)
    assert "".join(d["text"] for n, d in events if n == "token") == "fallback-ok"
    assert calls[0] == ("google", "gemini-3.6-flash")
    assert calls[-1] == ("google", "gemini-3.1-flash-lite")
    assert len(calls) == 2

    # 3) 5xx before first token -> fallback
    install_repo_fakes(monkeypatch)
    calls = []

    def graph_500(spec=None):
        calls.append((getattr(spec, "provider", None), getattr(spec, "model", None)))
        if spec and spec.model == "gemini-3.6-flash":
            return FakeGraph(raise_500)
        return FakeGraph(ok_stream)

    monkeypatch.setattr(chat_route.agent_graph, "get_graph", graph_500)
    app = create_app()
    resp = await _post(app, {"message": "oi", "provider": "google", "model": "gemini-3.6-flash"})
    events = parse_sse(resp.text)
    assert "".join(d["text"] for n, d in events if n == "token") == "fallback-ok"
    assert calls == [("google", "gemini-3.6-flash"), ("google", "gemini-3.1-flash-lite")]

    # 4) token already emitted -> NO model switch, error surfaced
    install_repo_fakes(monkeypatch)
    calls = []

    async def token_then_error(turn_input, config, stream_mode):
        yield (AIMessageChunk(content="parcial"), {"langgraph_node": "agent"})
        raise ServerError("503")

    def graph_after_token(spec=None):
        calls.append((getattr(spec, "provider", None), getattr(spec, "model", None)))
        return FakeGraph(token_then_error)

    monkeypatch.setattr(chat_route.agent_graph, "get_graph", graph_after_token)
    app = create_app()
    resp = await _post(app, {"message": "oi", "provider": "google", "model": "gemini-3.6-flash"})
    events = parse_sse(resp.text)
    names = [n for n, _ in events]
    assert "token" in names
    assert names[-1] == "error"
    assert "done" not in names
    # only the initially selected model was used; no fallback after token
    assert calls == [("google", "gemini-3.6-flash")]


async def test_structured_purpose_uses_groq_default(monkeypatch):
    install_repo_fakes(monkeypatch)
    monkeypatch.setattr(models.settings, "GROQ_API_KEY", "gsk")
    monkeypatch.setenv("GROQ_API_KEY", "gsk")
    calls = []

    def fake_get_graph(spec=None):
        calls.append((getattr(spec, "provider", None), getattr(spec, "model", None)))
        return FakeGraph(token_stream("planejado"))

    monkeypatch.setattr(chat_route.agent_graph, "get_graph", fake_get_graph)
    app = create_app()

    resp = await _post(app, {"message": "crie objetivos", "purpose": "structured"})
    assert resp.status_code == 200
    events = parse_sse(resp.text)
    assert [n for n, _ in events][-1] == "done"
    assert calls[0] == ("groq", "openai/gpt-oss-20b")
