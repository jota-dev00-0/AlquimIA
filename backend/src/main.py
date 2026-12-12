import time

from fastapi import FastAPI

from .routes import health


def create_app() -> FastAPI:
    app = FastAPI(title="AlquimIA")
    app.state.cold = True
    app.state.import_start = time.perf_counter()
    app.include_router(health.router)
    return app
