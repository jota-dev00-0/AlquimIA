import json

import pytest
from httpx import ASGITransport, AsyncClient
from langchain_core.messages import AIMessageChunk, ToolMessage

from src.agent import tools as tools_mod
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


def install_fakes(monkeypatch, chunks):
    log = []

    async def create_conversation(title, channel="pwa"):
        return {"id": "conv-src", "title": title}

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

    class FakeGraph:
        async def astream(self, turn_input, config, stream_mode="messages"):
            for chunk in chunks:
                yield chunk

    monkeypatch.setattr(chat_route.agent_graph, "get_graph", lambda: FakeGraph())
    return log


async def _post(app, payload):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post("/api/chat", json=payload, headers=AUTH)


def tool_chunk(artifact, content="resultado da busca"):
    return (
        ToolMessage(content=content, artifact=artifact, tool_call_id="call-1"),
        {"langgraph_node": "tools"},
    )


def agent_chunk(text):
    return (AIMessageChunk(content=text), {"langgraph_node": "agent"})


def test_tool_uses_tavily_contract():
    assert tools_mod.MAX_RESULTS == 5
    assert tools_mod.SEARCH_DEPTH == "basic"
    assert tools_mod.TIMEOUT_SECONDS == 10
    assert tools_mod.MAX_SOURCES == 8


def test_sources_filter_dedup_and_cap():
    artifact = [{"title": f"T{i}", "url": f"https://e/{i}"} for i in range(12)]
    artifact += [
        {"title": "dup", "url": "https://e/0"},
        {"title": "ftp", "url": "ftp://bad"},
        {"title": "js", "url": "javascript:alert(1)"},
    ]
    filtered = chat_route.merge_sources(
        [], chat_route.sources_from_artifact(artifact)
    )
    assert len(filtered) == 8
    assert [s["url"] for s in filtered] == [f"https://e/{i}" for i in range(8)]


async def test_chat_sources_before_done(monkeypatch):
    artifact = [
        {"title": "Origem A", "url": "https://a.example"},
        {"title": "Duplicada", "url": "https://a.example"},
        {"title": "Invalida", "url": "ftp://nope"},
        {"title": "Origem B", "url": "http://b.example"},
    ]
    chunks = [
        tool_chunk(artifact),
        agent_chunk("Encontrei "),
        agent_chunk("duas fontes."),
    ]
    log = install_fakes(monkeypatch, chunks)
    app = create_app()

    resp = await _post(app, {"conversation_id": None, "message": "pesquise"})
    assert resp.status_code == 200

    events = parse_sse(resp.text)
    names = [name for name, _ in events]
    assert names[0] == "conversation"
    assert "sources" in names
    assert names[-1] == "done"
    assert names.index("sources") < names.index("done")

    sources = next(data["sources"] for name, data in events if name == "sources")
    assert sources == [
        {"title": "Origem A", "url": "https://a.example"},
        {"title": "Origem B", "url": "http://b.example"},
    ]
    assert all(s["url"].startswith("http") for s in sources)

    assistant = next(
        e for e in log if e[0] == "create_message" and e[1] == "assistant"
    )
    assert assistant[3] == sources
    assert assistant[2] == "Encontrei duas fontes."


async def test_tavily_failure_does_not_break_stream(monkeypatch):
    # A failed tool returns the failure message with an empty artifact.
    chunks = [
        tool_chunk([], content=tools_mod.FAILURE_MESSAGE),
        agent_chunk("Não consegui buscar, mas posso ajudar."),
    ]
    log = install_fakes(monkeypatch, chunks)
    app = create_app()

    resp = await _post(app, {"conversation_id": None, "message": "pesquise"})
    assert resp.status_code == 200

    events = parse_sse(resp.text)
    names = [name for name, _ in events]
    assert "sources" not in names
    assert names[-1] == "done"

    assistant = next(
        e for e in log if e[0] == "create_message" and e[1] == "assistant"
    )
    assert assistant[3] == []
    assert "Não consegui buscar" in assistant[2]
