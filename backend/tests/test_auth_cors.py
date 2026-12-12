import pytest
from httpx import ASGITransport, AsyncClient

from src import auth
from src.main import create_app

ALLOWED = "http://localhost:5173"
TOKEN = "test-token"


def _app_with_probe():
    app = create_app()
    app.add_api_route("/api/protected", lambda: {"ok": True}, methods=["GET"])
    return app


async def _request(app, method, path, headers=None):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.request(method, path, headers=headers or {})


async def test_auth_required_and_cors():
    app = _app_with_probe()

    # No token -> 401 with contract body.
    resp = await _request(app, "GET", "/api/protected")
    assert resp.status_code == 401
    assert resp.json() == auth.UNAUTHORIZED_BODY

    # Wrong token -> 401.
    resp = await _request(
        app, "GET", "/api/protected", {"Authorization": "Bearer wrong"}
    )
    assert resp.status_code == 401

    # Malformed scheme -> 401.
    resp = await _request(
        app, "GET", "/api/protected", {"Authorization": "Token test-token"}
    )
    assert resp.status_code == 401

    # Correct token -> passes.
    resp = await _request(
        app, "GET", "/api/protected", {"Authorization": f"Bearer {TOKEN}"}
    )
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}

    # Health stays public.
    resp = await _request(app, "GET", "/api/health")
    assert resp.status_code == 200


async def test_cors_restricted_to_allowed_origin():
    app = _app_with_probe()

    allowed = await _request(app, "GET", "/api/health", {"Origin": ALLOWED})
    assert allowed.headers.get("access-control-allow-origin") == ALLOWED

    denied = await _request(
        app, "GET", "/api/health", {"Origin": "http://evil.example"}
    )
    assert "access-control-allow-origin" not in denied.headers

    # Preflight for a protected route works without a token.
    preflight = await _request(
        app,
        "OPTIONS",
        "/api/protected",
        {
            "Origin": ALLOWED,
            "Access-Control-Request-Method": "GET",
        },
    )
    assert preflight.status_code in (200, 204)
    assert preflight.headers.get("access-control-allow-origin") == ALLOWED


async def test_401_carries_cors_headers():
    app = _app_with_probe()
    resp = await _request(app, "GET", "/api/protected", {"Origin": ALLOWED})
    assert resp.status_code == 401
    assert resp.headers.get("access-control-allow-origin") == ALLOWED


def test_allowed_origins_parsing(monkeypatch):
    monkeypatch.setattr(
        auth.settings, "ALLOWED_ORIGIN", "https://a.example/, https://b.example"
    )
    assert auth.allowed_origins() == ["https://a.example", "https://b.example"]
