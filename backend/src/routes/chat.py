"""POST /api/chat: Server-Sent Events streaming with persistence."""

import asyncio
import contextlib
import json

from fastapi import APIRouter
from fastapi.responses import JSONResponse, StreamingResponse
from langchain_core.messages import HumanMessage, ToolMessage
from pydantic import BaseModel, Field

from .. import repositories
from ..agent import graph as agent_graph
from ..agent import retry
from ..agent.graph import extract_text
from ..agent.tools import is_http_url

router = APIRouter()

MAX_SOURCES = 8
PING_SECONDS = 15

NOT_FOUND = {"error": {"code": "not_found", "message": "Conversa não encontrada."}}


class ChatRequest(BaseModel):
    conversation_id: str | None = None
    message: str = Field(min_length=1, max_length=8000)


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def sources_from_artifact(artifact) -> list[dict]:
    result: list[dict] = []
    if isinstance(artifact, list):
        for item in artifact:
            if not isinstance(item, dict):
                continue
            url = item.get("url")
            if not is_http_url(url):
                continue
            result.append({"title": item.get("title") or "", "url": url})
    return result


def merge_sources(current: list[dict], new: list[dict]) -> list[dict]:
    seen = {source["url"] for source in current}
    for item in new:
        if item["url"] in seen:
            continue
        seen.add(item["url"])
        current.append(item)
        if len(current) >= MAX_SOURCES:
            break
    return current[:MAX_SOURCES]


async def graph_events(graph, turn_input, config):
    """Yield ("token", text) and ("sources", list) from the graph message stream."""
    async for chunk, meta in graph.astream(
        turn_input, config, stream_mode="messages"
    ):
        if isinstance(chunk, ToolMessage):
            found = sources_from_artifact(getattr(chunk, "artifact", None))
            if found:
                yield ("sources", found)
            continue
        if (meta or {}).get("langgraph_node") != "agent":
            continue
        text = extract_text(getattr(chunk, "content", ""))
        if text:
            yield ("token", text)


async def stream_turn(graph, conversation_id: str, message: str):
    """Async generator producing SSE frames for one turn."""
    queue: asyncio.Queue = asyncio.Queue()
    config = {"configurable": {"thread_id": conversation_id}}
    turn_input = {"messages": [HumanMessage(content=message)]}

    def open_stream(attempt: int):
        # First attempt sends the new user message; retries resume from the
        # checkpoint (input=None) to avoid duplicating it.
        return graph_events(
            graph, turn_input if attempt == 0 else None, config
        )

    async def producer():
        try:
            async for event in retry.stream_with_retry(open_stream):
                await queue.put(("event", event))
            await queue.put(("end", None))
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - mapped to a contract error event
            await queue.put(("error", exc))

    task = asyncio.create_task(producer())
    parts: list[str] = []
    sources: list[dict] = []
    try:
        yield sse("conversation", {"conversation_id": conversation_id})
        while True:
            try:
                kind, payload = await asyncio.wait_for(
                    queue.get(), timeout=PING_SECONDS
                )
            except asyncio.TimeoutError:
                yield ": ping\n\n"
                continue

            if kind == "end":
                break
            if kind == "error":
                code, text = retry.map_exception(payload)
                yield sse("error", {"code": code, "message": text})
                return

            event_name, value = payload
            if event_name == "error":
                yield sse("error", value)
                return
            if event_name == "sources":
                merge_sources(sources, value)
                continue
            if event_name == "token":
                parts.append(value)
                yield sse("token", {"text": value})

        if sources:
            yield sse("sources", {"sources": sources})
        assistant_text = "".join(parts)
        saved = await repositories.create_message(
            conversation_id, "assistant", assistant_text, sources
        )
        await repositories.touch_conversation(conversation_id)
        message_id = str(saved["id"]) if isinstance(saved, dict) else str(saved)
        yield sse("done", {"message_id": message_id})
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await task


@router.post("/api/chat")
async def chat(payload: ChatRequest):
    conversation_id = payload.conversation_id

    if conversation_id is not None:
        conversation = await repositories.get_conversation(conversation_id)
        if conversation is None:
            return JSONResponse(status_code=404, content=NOT_FOUND)
        conversation_id = str(conversation["id"])
    else:
        conversation = await repositories.create_conversation(
            payload.message[:60], channel="pwa"
        )
        conversation_id = str(conversation["id"])

    # Persist the user message before calling the model.
    await repositories.create_message(conversation_id, "user", payload.message)
    await repositories.touch_conversation(conversation_id)

    graph = agent_graph.get_graph()
    return StreamingResponse(
        stream_turn(graph, conversation_id, payload.message),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
