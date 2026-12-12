import json

import pytest
from httpx import ASGITransport, AsyncClient
from langchain_core.messages import AIMessageChunk, HumanMessage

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
    def __init__(self, chunks, log):
        self.chunks = chunks
        self.log = log
        self.calls = []

    async def astream(self, turn_input, config, stream_mode="messages"):
        self.calls.append((turn_input, config, stream_mode))
        for chunk in self.chunks:
            self.log.append(("model_chunk", chunk[0].content))
            yield chunk


def install_fakes(monkeypatch, conversation_row, chunks, assistant_id="msg-a"):
    log = []

    async def create_conversation(title, channel="pwa"):
        log.append(("create_conversation", title, channel))
        return {"id": "conv-new", "title": title}

    async def get_conversation(conversation_id):
        log.append(("get_conversation", conversation_id))
        return conversation_row

    async def create_message(conversation_id, role, content, sources=None):
        log.append(("create_message", role, content, sources))
        return {"id": assistant_id if role == "assistant" else "msg-user"}

    async def touch_conversation(conversation_id):
        log.append(("touch", conversation_id))

    monkeypatch.setattr(chat_route.repositories, "create_conversation", create_conversation)
    monkeypatch.setattr(chat_route.repositories, "get_conversation", get_conversation)
    monkeypatch.setattr(chat_route.repositories, "create_message", create_message)
    monkeypatch.setattr(chat_route.repositories, "touch_conversation", touch_conversation)

    fake_graph = FakeGraph(chunks, log)
    monkeypatch.setattr(chat_route.agent_graph, "get_graph", lambda: fake_graph)
    return log, fake_graph


def tokens_chunks():
    return [
        (AIMessageChunk(content="Olá "), {"langgraph_node": "agent"}),
        (AIMessageChunk(content=""), {"langgraph_node": "agent"}),
        (AIMessageChunk(content="mundo"), {"langgraph_node": "agent"}),
    ]


async def _post(app, payload, headers=None):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(
            "/api/chat", json=payload, headers=AUTH if headers is None else headers
        )


async def test_chat_sse_happy_path(monkeypatch):
    log, fake_graph = install_fakes(monkeypatch, None, tokens_chunks())
    app = create_app()

    resp = await _post(app, {"conversation_id": None, "message": "Olá agente"})
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")
    cache = resp.headers["cache-control"]
    assert "no-cache" in cache and "no-transform" in cache
    assert resp.headers["x-accel-buffering"] == "no"

    events = parse_sse(resp.text)
    names = [name for name, _ in events]
    assert names[0] == "conversation"
    assert names[-1] == "done"
    assert events[0][1]["conversation_id"] == "conv-new"

    token_text = "".join(data["text"] for name, data in events if name == "token")
    assert token_text == "Olá mundo"
    assert events[-1][1]["message_id"] == "msg-a"

    # Conversation created with title from first 60 chars, channel pwa.
    assert ("create_conversation", "Olá agente", "pwa") in log

    # User message persisted before the model is called; assistant only after tokens.
    user_idx = log.index(("create_message", "user", "Olá agente", None))
    model_idx = log.index(("model_chunk", "Olá "))
    assert user_idx < model_idx
    assistant_entries = [i for i, e in enumerate(log) if e[:2] == ("create_message", "assistant")]
    assert assistant_entries
    assistant_idx = assistant_entries[0]
    assert ("create_message", "assistant", "Olá mundo", []) in log
    last_chunk_idx = max(i for i, e in enumerate(log) if e[0] == "model_chunk")
    assert assistant_idx > last_chunk_idx

    # Graph received only the new user message with thread_id = conversation_id.
    turn_input, config, stream_mode = fake_graph.calls[0]
    assert stream_mode == "messages"
    assert config["configurable"]["thread_id"] == "conv-new"
    msgs = turn_input["messages"]
    assert len(msgs) == 1 and isinstance(msgs[0], HumanMessage)
    assert msgs[0].content == "Olá agente"


async def test_chat_existing_conversation_uses_thread_id(monkeypatch):
    log, fake_graph = install_fakes(
        monkeypatch, {"id": "conv-existing", "title": "t"}, tokens_chunks()
    )
    app = create_app()

    resp = await _post(
        app, {"conversation_id": "conv-existing", "message": "continuar"}
    )
    assert resp.status_code == 200
    assert not any(e[0] == "create_conversation" for e in log)
    assert fake_graph.calls[0][1]["configurable"]["thread_id"] == "conv-existing"


async def test_chat_missing_conversation_returns_404_before_stream(monkeypatch):
    log, fake_graph = install_fakes(monkeypatch, None, tokens_chunks())
    app = create_app()

    resp = await _post(
        app, {"conversation_id": "missing", "message": "oi"}
    )
    assert resp.status_code == 404
    assert resp.headers["content-type"].startswith("application/json")
    assert resp.json()["error"]["code"] == "not_found"
    assert fake_graph.calls == []
    assert not any(e[0] == "create_message" for e in log)


async def test_chat_invalid_body_returns_422(monkeypatch):
    log, fake_graph = install_fakes(monkeypatch, None, tokens_chunks())
    app = create_app()

    resp = await _post(app, {"conversation_id": None, "message": ""})
    assert resp.status_code == 422
    assert resp.headers["content-type"].startswith("application/json")
    assert fake_graph.calls == []


async def test_chat_requires_auth(monkeypatch):
    install_fakes(monkeypatch, None, tokens_chunks())
    app = create_app()
    resp = await _post(app, {"conversation_id": None, "message": "oi"}, headers={})
    assert resp.status_code == 401
