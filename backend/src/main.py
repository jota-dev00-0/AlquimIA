import time

from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware

from .auth import AuthMiddleware, allowed_origins
from .routes import chat, conversations, health


def create_app() -> FastAPI:
    app = FastAPI(title="AlquimIA")
    app.state.cold = True
    app.state.import_start = time.perf_counter()

    # Auth added first, CORS second so CORS wraps auth and 401 responses still
    # carry CORS headers for the browser.
    app.add_middleware(AuthMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins(),
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(conversations.router)
    app.include_router(chat.router)
    return app
