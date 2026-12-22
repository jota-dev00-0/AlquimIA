"""LangGraph agent: a two-node graph (agent + tools) with a Postgres checkpointer."""

from langchain_core.messages import (
    AIMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import END, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode

from ..config import settings
from .prompts import build_system_prompt
from .tools import web_search
from .proposals import propose_notion_plan, propose_calendar_event

MAX_TOOL_CYCLES = 3
LIMIT_LINE = "\n\nAtingi o limite de 3 buscas nesta resposta."


def get_model() -> ChatGoogleGenerativeAI:
    return ChatGoogleGenerativeAI(
        model=settings.LLM_MODEL,
        api_key=settings.GEMINI_API_KEY,
        temperature=0.3,
        streaming=True,
        timeout=60,
        max_retries=0,
    )


def extract_text(content) -> str:
    """Extract only text from a message content that may be str or a list of parts."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                text = item.get("text")
                if isinstance(text, str):
                    parts.append(text)
            else:
                text = getattr(item, "text", None)
                if isinstance(text, str):
                    parts.append(text)
        return "".join(parts)
    return str(content)


def count_tool_cycles(messages) -> int:
    count = 0
    for message in reversed(messages):
        if isinstance(message, HumanMessage):
            break
        if isinstance(message, ToolMessage):
            count += 1
    return count


def _with_limit_line(message: AIMessage) -> AIMessage:
    text = extract_text(getattr(message, "content", ""))
    return AIMessage(content=text + LIMIT_LINE, id=getattr(message, "id", None))


def make_agent_node(llm, tools):
    llm_with_tools = llm.bind_tools(tools)

    async def agent(state, config=None):
        messages = state["messages"]
        system = SystemMessage(content=build_system_prompt())
        cycles = count_tool_cycles(messages)
        if cycles >= MAX_TOOL_CYCLES:
            response = await llm.ainvoke([system, *messages])
            response = _with_limit_line(response)
        else:
            response = await llm_with_tools.ainvoke([system, *messages])
        return {"messages": [response]}

    return agent


def should_continue(state) -> str:
    last = state["messages"][-1]
    if getattr(last, "tool_calls", None):
        return "tools"
    return END


def build_graph(checkpointer, model=None, tools=None):
    tools = list(tools) if tools is not None else [web_search, propose_notion_plan, propose_calendar_event]
    llm = model if model is not None else get_model()

    graph = StateGraph(MessagesState)
    graph.add_node("agent", make_agent_node(llm, tools))
    graph.add_node("tools", ToolNode(tools))
    graph.set_entry_point("agent")
    graph.add_conditional_edges("agent", should_continue, {"tools": "tools", END: END})
    def after_tools(state):
        for message in reversed(state['messages']):
            if not isinstance(message, ToolMessage):
                break
            if message.name in ('propose_notion_plan','propose_calendar_event'):
                return END
        return 'agent'
    graph.add_conditional_edges('tools', after_tools, {'agent':'agent', END:END})
    return graph.compile(checkpointer=checkpointer)


_graphs: dict[str, object] = {}


def _graph_key(model_spec) -> str:
    if model_spec is None:
        return "default"
    return f"{model_spec.provider}:{model_spec.model}"


def get_graph(model_spec=None):
    """Compile/reuse a graph per model spec with the shared Postgres checkpointer."""
    global _graphs
    key = _graph_key(model_spec)
    if key not in _graphs:
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

        from ..db import get_pool
        from .models import build_chat_model

        checkpointer = AsyncPostgresSaver(get_pool())
        model = build_chat_model(model_spec) if model_spec is not None else None
        _graphs[key] = build_graph(checkpointer, model=model)
    return _graphs[key]


def reset_graphs():
    global _graphs
    _graphs = {}
