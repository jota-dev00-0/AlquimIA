import time

from fastapi import APIRouter, Request

router = APIRouter()


@router.get("/api/health")
async def health(request: Request) -> dict:
    cold = bool(getattr(request.app.state, "cold", True))
    request.app.state.cold = False
    import_start = getattr(request.app.state, "import_start", time.perf_counter())
    import_ms = round((time.perf_counter() - import_start) * 1000, 2)
    return {"status": "ok", "cold": cold, "import_ms": import_ms}
