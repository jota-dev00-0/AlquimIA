"""POST /api/chat: Server-Sent Events streaming with persistence."""

import asyncio
import contextlib
import json
import logging

from fastapi import APIRouter
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse, StreamingResponse
from langchain_core.messages import HumanMessage, ToolMessage
from pydantic import BaseModel, Field

from .. import repositories
from ..agent import graph as agent_graph
from ..agent import retry
from ..agent.graph import extract_text
from ..agent.models import ModelSelectionError, fallback_plan, provider_configured, resolve_selection
from ..agent.tools import is_http_url

router = APIRouter()
logger = logging.getLogger(__name__)

MAX_SOURCES = 8
PING_SECONDS = 15
FIRST_TOKEN_TIMEOUT_SECONDS = 15

NOT_FOUND = {"error": {"code": "not_found", "message": "Conversa não encontrada."}}


class ChatRequest(BaseModel):
    conversation_id: str | None = None
    message: str = Field(min_length=1, max_length=8000)
    provider: str | None = None
    model: str | None = None
    purpose: str = "chat"


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(jsonable_encoder(data), ensure_ascii=False)}\n\n"


def _error_payload(code: str, message: str) -> dict:
    return {"error": {"code": code, "message": message}}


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
            artifact=getattr(chunk, 'artifact', None)
            if isinstance(artifact, dict) and artifact.get('kind') in ('notion_plan','calendar_event'):
                yield ('proposal', artifact)
            elif getattr(chunk, 'name', '') in ('propose_notion_plan','propose_calendar_event'):
                yield ('error', {'code':'invalid_proposal','message':'A proposta é inválida. Confira os dados e tente novamente.'})
            found = sources_from_artifact(getattr(chunk, "artifact", None))
            if found:
                yield ("sources", found)
            continue
        if (meta or {}).get("langgraph_node") != "agent":
            continue
        text = extract_text(getattr(chunk, "content", ""))
        if text:
            yield ("token", text)


async def stream_turn(graph, conversation_id: str, message: str, model_specs=None):
    """Async generator producing SSE frames for one turn."""
    config = {"configurable": {"thread_id": conversation_id}}
    turn_input = {"messages": [HumanMessage(content=message)]}
    specs = list(model_specs) if model_specs else [None]

    proposals: list[dict] = []
    parts: list[str] = []
    sources: list[dict] = []
    emitted_any = False
    yield sse("conversation", {"conversation_id": conversation_id})

    for index, spec in enumerate(specs):
        queue: asyncio.Queue = asyncio.Queue()
        if spec is None:
            current_graph = graph
        elif index == 0 and graph is not None:
            current_graph = graph
        else:
            try:
                current_graph = agent_graph.get_graph(spec)
            except TypeError:
                current_graph = agent_graph.get_graph()

        def open_stream(attempt: int, _graph=current_graph):
            # First attempt sends the new user message; retries/fallback resume
            # from the checkpoint (input=None) to avoid duplicating it.
            return graph_events(_graph, turn_input if index == 0 and attempt == 0 else None, config)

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
        first_token_seen = False
        timed_out_before_first = False
        fallback_exc = None
        try:
            while True:
                try:
                    timeout = FIRST_TOKEN_TIMEOUT_SECONDS if not first_token_seen else PING_SECONDS
                    kind, payload = await asyncio.wait_for(queue.get(), timeout=timeout)
                except asyncio.TimeoutError:
                    if not first_token_seen:
                        timed_out_before_first = True
                        fallback_exc = asyncio.TimeoutError()
                        break
                    yield ": ping\n\n"
                    continue

                if kind == "end":
                    break
                if kind == "error":
                    if not first_token_seen and retry.is_pre_first_token_fallback_error(payload):
                        fallback_exc = payload
                        break
                    code, text = retry.map_exception(payload)
                    yield sse("error", {"code": code, "message": text})
                    return

                event_name, value = payload
                if event_name == "error":
                    if not first_token_seen and index < len(specs) - 1:
                        # retry.stream_with_retry already exhausted same-model 429 retries
                        fallback_exc = Exception(value.get("code", "internal"))
                        break
                    yield sse("error", value)
                    return
                if event_name == 'proposal':
                    proposals.append(value)
                    first_token_seen = True
                    continue
                if event_name == "sources":
                    merge_sources(sources, value)
                    continue
                if event_name == "token":
                    first_token_seen = True
                    emitted_any = True
                    parts.append(value)
                    yield sse("token", {"text": value})
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task

        if fallback_exc is not None and not first_token_seen and index < len(specs) - 1:
            logger.warning(
                "chat model fallback",
                extra={
                    "provider": getattr(spec, "provider", None),
                    "model": getattr(spec, "model", None),
                    "error_code": retry.map_exception(fallback_exc)[0],
                },
            )
            continue
        if timed_out_before_first and not first_token_seen and index >= len(specs) - 1:
            code, text = retry.map_exception(asyncio.TimeoutError())
            yield sse("error", {"code": code, "message": text})
            return
        if fallback_exc is not None and not first_token_seen:
            code, text = retry.map_exception(fallback_exc)
            # if it was a pre-token fallback-eligible error but no more specs, expose mapped error
            if code in (retry.MODEL_NOT_FOUND, retry.PROVIDER_NOT_CONFIGURED, retry.RATE_LIMITED, retry.TIMEOUT) and index >= len(specs) - 1:
                yield sse("error", {"code": code, "message": text})
                return
            yield sse("error", {"code": code, "message": text})
            return

        # success path (stream ended)
        if sources:
            yield sse("sources", {"sources": sources})
        assistant_text = "".join(parts)
        saved = await repositories.create_message(
            conversation_id, "assistant", assistant_text, sources
        )
        await repositories.touch_conversation(conversation_id)
        message_id = str(saved["id"]) if isinstance(saved, dict) else str(saved)
        if proposals:
            from ..proposal_service import persist
            from ..google_oauth import IntegrationError
            try:
                actions = await persist(proposals, conversation_id, message_id)
            except Exception as exc:
                code = exc.code if isinstance(exc, IntegrationError) else 'invalid_proposal'
                yield sse('error', {'code':code, 'message':'Não foi possível preparar a proposta. Verifique a configuração e os dados.'})
                return
            for action in actions:
                yield sse('action', action)
        yield sse("done", {"message_id": message_id})
        return

    # no specs succeeded
    yield sse("error", {"code": retry.MODEL_UNAVAILABLE, "message": retry.ERROR_MESSAGES[retry.MODEL_UNAVAILABLE]})


@router.post("/api/chat")
async def chat(payload: ChatRequest):
    conversation_id = payload.conversation_id

    try:
        selected = resolve_selection(payload.provider, payload.model, payload.purpose)
    except ModelSelectionError as exc:
        return JSONResponse(status_code=422, content=_error_payload(exc.code, exc.message))

    if not provider_configured(selected.provider):
        code, message = retry.PROVIDER_NOT_CONFIGURED, retry.ERROR_MESSAGES[retry.PROVIDER_NOT_CONFIGURED]
        return JSONResponse(status_code=503, content=_error_payload(code, message))

    plan = fallback_plan(selected)
    if not plan:
        return JSONResponse(
            status_code=503,
            content=_error_payload(retry.MODEL_UNAVAILABLE, retry.ERROR_MESSAGES[retry.MODEL_UNAVAILABLE]),
        )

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

    try:
        graph = agent_graph.get_graph(plan[0])
    except TypeError:
        graph = agent_graph.get_graph()
    return StreamingResponse(
        stream_turn(graph, conversation_id, payload.message, model_specs=plan),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
