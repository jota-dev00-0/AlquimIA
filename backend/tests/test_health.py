import pytest
from httpx import ASGITransport, AsyncClient

from src.main import create_app


async def _get(app, path):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(path)


async def test_health_contract():
    app = create_app()
    response = await _get(app, "/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert isinstance(body["cold"], bool)
    assert isinstance(body["import_ms"], (int, float))


async def test_health_cold_toggle():
    app = create_app()
    first = await _get(app, "/api/health")
    second = await _get(app, "/api/health")
    assert first.status_code == 200 and second.status_code == 200
    assert first.json()["cold"] is True
    assert second.json()["cold"] is False
