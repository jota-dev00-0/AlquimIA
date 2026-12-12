from fastapi import APIRouter
from fastapi.responses import JSONResponse

from ..repositories import get_conversation, list_conversations, list_messages

router = APIRouter()

MAX_CONVERSATIONS = 50

NOT_FOUND = {
    "error": {"code": "not_found", "message": "Conversa não encontrada."}
}


@router.get("/api/conversations")
async def conversations():
    items = await list_conversations(limit=MAX_CONVERSATIONS)
    return items[:MAX_CONVERSATIONS]


@router.get("/api/conversations/{conversation_id}/messages")
async def conversation_messages(conversation_id: str):
    conversation = await get_conversation(conversation_id)
    if conversation is None:
        return JSONResponse(status_code=404, content=NOT_FOUND)
    return await list_messages(conversation_id)
