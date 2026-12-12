import re

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver

from src.agent import graph as graph_mod
from src.agent import tools as tools_mod
from src.agent.prompts import build_system_prompt


def test_prompt_contract():
    prompt = build_system_prompt(today="2026-12-12")
    assert "2026-12-12" in prompt
    assert "America/Sao_Paulo" in prompt
    assert "português do Brasil" in prompt
    assert "web_search" in prompt

    # default uses America/Sao_Paulo date (YYYY-MM-DD).
    default_prompt = build_system_prompt()
    assert re.search(r"\d{4}-\d{2}-\d{2}", default_prompt)


def test_web_search_filters_urls_and_source_artifact():
    class FakeClient:
        def __init__(self):
            self.calls = []

        def search(self, **kwargs):
            self.calls.append(kwargs)
            return {
                "results": [
                    {"title": "Ok", "url": "https://ok.example/a", "content": "x" * 900},
                    {"title": "Ftp", "url": "ftp://bad.example", "content": "no"},
                    {"title": "Js", "url": "javascript:alert(1)", "content": "no"},
                    {"title": "Ok2", "url": "http://ok2.example/b", "content": "y"},
                ]
            }

    client = FakeClient()
    content, sources = tools_mod.run_web_search("q", client=client)

    assert [s["url"] for s in sources] == [
        "https://ok.example/a",
        "http://ok2.example/b",
    ]
    assert sources[0] == {"title": "Ok", "url": "https://ok.example/a"}
    assert "ftp://" not in content and "javascript:" not in content
    assert "https://ok.example/a" in content
    # snippet trimmed to <= 500 chars
    assert "x" * 501 not in content

    call = client.calls[0]
    assert call["max_results"] == 5
    assert call["search_depth"] == "basic"
    assert call["timeout"] == 10


def test_web_search_failure_is_graceful():
    class BrokenClient:
        def search(self, **kwargs):
            raise RuntimeError("tavily down")

    content, sources = tools_mod.run_web_search("q", client=BrokenClient())
    assert content == tools_mod.FAILURE_MESSAGE
    assert sources == []


def test_web_search_tool_is_registered():
    assert tools_mod.web_search.name == "web_search"


def test_extract_text_handles_str_and_parts():
    assert graph_mod.extract_text("abc") == "abc"
    assert (
        graph_mod.extract_text(
            [{"type": "text", "text": "a"}, {"type": "text", "text": "b"}]
        )
        == "ab"
    )
    assert graph_mod.extract_text(None) == ""


@tool
def fake_search(query: str) -> str:
    """Ferramenta de busca falsa para o teste."""
    return "resultado falso"


class FakeBoundModel:
    def __init__(self, parent):
        self.parent = parent

    async def ainvoke(self, messages, config=None):
        cycles = 0
        for message in reversed(messages):
            if isinstance(message, HumanMessage):
                break
            if isinstance(message, ToolMessage):
                cycles += 1
        self.parent.bound_calls += 1
        return AIMessage(
            content="",
            tool_calls=[
                {"name": "fake_search", "args": {"query": "q"}, "id": f"call{cycles}"}
            ],
        )


class FakeModel:
    def __init__(self):
        self.bound_calls = 0
        self.plain_calls = 0

    def bind_tools(self, tools, **kwargs):
        return FakeBoundModel(self)

    async def ainvoke(self, messages, config=None):
        self.plain_calls += 1
        return AIMessage(content="resposta final")


async def test_graph_limits_tool_cycles_to_three():
    model = FakeModel()
    graph = graph_mod.build_graph(InMemorySaver(), model=model, tools=[fake_search])

    result = await graph.ainvoke(
        {"messages": [HumanMessage(content="oi")]},
        config={"configurable": {"thread_id": "conv-1"}},
    )

    messages = result["messages"]
    tool_messages = [m for m in messages if isinstance(m, ToolMessage)]
    assert len(tool_messages) == 3
    assert model.bound_calls == 3
    assert model.plain_calls == 1

    final = messages[-1]
    assert isinstance(final, AIMessage)
    text = graph_mod.extract_text(final.content)
    assert "resposta final" in text
    assert "limite" in text.lower()
