"""Tavily-backed web_search tool with source filtering and graceful failure."""

from urllib.parse import urlparse

from langchain_core.tools import tool
from tavily import TavilyClient

from ..config import settings

MAX_RESULTS = 5
SEARCH_DEPTH = "basic"
TIMEOUT_SECONDS = 10
MAX_SOURCES = 8
SNIPPET_LIMIT = 500

FAILURE_MESSAGE = "A busca falhou. Responda sem busca e avise o usuário."
NO_RESULTS_MESSAGE = "Nenhum resultado encontrado para a busca."


def _make_client() -> TavilyClient:
    return TavilyClient(api_key=settings.TAVILY_API_KEY)


def is_http_url(url: str) -> bool:
    if not isinstance(url, str):
        return False
    parsed = urlparse(url)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def run_web_search(query: str, client=None) -> tuple[str, list[dict]]:
    client = client or _make_client()
    try:
        response = client.search(
            query=query,
            max_results=MAX_RESULTS,
            search_depth=SEARCH_DEPTH,
            timeout=TIMEOUT_SECONDS,
        )
    except Exception:
        return FAILURE_MESSAGE, []

    results = []
    if isinstance(response, dict):
        results = response.get("results") or []

    lines: list[str] = []
    sources: list[dict] = []
    for item in results:
        if not isinstance(item, dict):
            continue
        url = item.get("url") or ""
        if not is_http_url(url):
            continue
        title = (item.get("title") or "").strip()
        snippet = (item.get("content") or "").strip()[:SNIPPET_LIMIT]
        sources.append({"title": title, "url": url})
        lines.append(f"{len(sources)}. {title}\n{url}\n{snippet}")
        if len(sources) >= MAX_SOURCES:
            break

    if not sources:
        return NO_RESULTS_MESSAGE, []

    return "\n\n".join(lines), sources


@tool(response_format="content_and_artifact")
def web_search(query: str) -> tuple[str, list[dict]]:
    """Pesquisa na web por informações atuais e retorna resultados citáveis."""
    return run_web_search(query)
