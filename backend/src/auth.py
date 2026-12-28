"""Bearer token authentication middleware and CORS origin helpers."""

import secrets

from starlette.datastructures import Headers
from starlette.responses import JSONResponse

from .config import settings

UNAUTHORIZED_BODY = {
    "error": {"code": "unauthorized", "message": "Token inválido ou ausente."}
}

PUBLIC_PATHS = ("/api/routine/deliver", "/api/discord/interactions", "/api/health", "/api/oauth/google/callback")


def allowed_origins() -> list[str]:
    raw = settings.ALLOWED_ORIGIN or ""
    return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]


def extract_bearer(header: str | None) -> str | None:
    if not header:
        return None
    parts = header.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    return token or None


def token_is_valid(header: str | None) -> bool:
    token = extract_bearer(header)
    if token is None:
        return False
    return secrets.compare_digest(token, settings.APP_TOKEN)


def unauthorized_response() -> JSONResponse:
    return JSONResponse(UNAUTHORIZED_BODY, status_code=401)


def _is_public(path: str) -> bool:
    normalized = path.rstrip("/") or "/"
    return normalized in PUBLIC_PATHS


class AuthMiddleware:
    """Pure ASGI middleware that protects every /api/* route except public ones."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        method = scope.get("method", "")

        if (
            method == "OPTIONS"
            or _is_public(path)
            or not path.startswith("/api")
        ):
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        if not token_is_valid(headers.get("authorization")):
            await unauthorized_response()(scope, receive, send)
            return

        await self.app(scope, receive, send)
