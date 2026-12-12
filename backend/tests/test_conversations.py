from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from src.main import create_app
from src.routes import conversations as conv_route

TOKEN = "test-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def _client(app):
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_conversations_endpoints(monkeypatch):
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    fake_conversations = [
        {
            "id": f"00000000-0000-0000-0000-{i:012d}",
            "title": f"Conversa {i}",
            "updated_at": (base - timedelta(minutes=i)).isoformat(),
        }
        for i in range(60)
    ]
    calls = {}

    async def fake_list(limit=50):
        calls["limit"] = limit
        return fake_conversations

    async def fake_get(conversation_id):
        calls["get"] = conversation_id
        return {"id": conversation_id, "title": "t", "channel": "pwa"}

    fake_messages = [
        {"id": "m1", "role": "user", "content": "oi", "sources": [], "created_at": "2026-01-01T00:00:00Z"},
        {"id": "m2", "role": "assistant", "content": "olá", "sources": [], "created_at": "2026-01-01T00:00:05Z"},
    ]

    async def fake_list_messages(conversation_id):
        calls["list_messages"] = conversation_id
        return fake_messages

    monkeypatch.setattr(conv_route, "list_conversations", fake_list)
    monkeypatch.setattr(conv_route, "get_conversation", fake_get)
    monkeypatch.setattr(conv_route, "list_messages", fake_list_messages)

    app = create_app()
    async with _client(app) as client:
        resp = await client.get("/api/conversations", headers=AUTH)
        assert resp.status_code == 200
        body = resp.json()
        assert calls["limit"] == 50
        assert len(body) == 50
        assert set(body[0]) == {"id", "title", "updated_at"}
        assert body[0]["id"] == fake_conversations[0]["id"]

        conv_id = "11111111-1111-1111-1111-111111111111"
        resp = await client.get(
            f"/api/conversations/{conv_id}/messages", headers=AUTH
        )
        assert resp.status_code == 200
        msgs = resp.json()
        assert calls["list_messages"] == conv_id
        assert [m["role"] for m in msgs] == ["user", "assistant"]
        assert set(msgs[0]) == {"id", "role", "content", "sources", "created_at"}


async def test_messages_missing_conversation_returns_404(monkeypatch):
    async def fake_get(conversation_id):
        return None

    monkeypatch.setattr(conv_route, "get_conversation", fake_get)

    app = create_app()
    async with _client(app) as client:
        resp = await client.get(
            "/api/conversations/does-not-exist/messages", headers=AUTH
        )
        assert resp.status_code == 404
        assert resp.json()["error"]["code"] == "not_found"


async def test_conversations_require_auth():
    app = create_app()
    async with _client(app) as client:
        resp = await client.get("/api/conversations")
        assert resp.status_code == 401
        assert resp.json()["error"]["code"] == "unauthorized"
