from fastapi import APIRouter

from ..agent.models import public_catalog

router = APIRouter()


@router.get("/api/models")
async def get_models():
    return public_catalog()
