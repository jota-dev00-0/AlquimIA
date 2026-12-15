import pytest
from httpx import ASGITransport, AsyncClient

from src.main import create_app

TOKEN = "test-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


async def _get(app, path, headers=None):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(path, headers=AUTH if headers is None else headers)


async def test_models_endpoint_returns_catalog():
    app = create_app()
    resp = await _get(app, "/api/models")
    assert resp.status_code == 200
    body = resp.json()
    assert body["default"] == {"provider": "google", "model": "gemini-3.6-flash"}
    providers = {p["id"]: [m["id"] for m in p["models"]] for p in body["providers"]}
    assert providers["google"] == ["gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
    assert providers["groq"] == ["openai/gpt-oss-20b", "openai/gpt-oss-120b"]


async def test_models_endpoint_requires_auth():
    app = create_app()
    resp = await _get(app, "/api/models", headers={})
    assert resp.status_code == 401
