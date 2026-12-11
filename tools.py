"""Research tools shared by every model.

Each tool is a plain function plus a JSON Schema, so the same tools work with
Claude and GPT. No LangChain needed.
"""

import os
from dataclasses import dataclass
from datetime import datetime
from typing import Callable

import requests

HTTP_HEADERS = {"User-Agent": "ContentGenerator/2.0 (research tool; python-requests)"}


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    schema: dict
    func: Callable[..., str]


def _obj(**props) -> dict:
    return {
        "type": "object",
        "properties": props,
        "required": list(props),
        "additionalProperties": False,
    }


# ── Web search (Tavily) ────────────────────────────────────────────────────────
_tavily = None


def web_search(query: str) -> str:
    """Search the web with Tavily and return the answer plus the top results."""
    global _tavily
    if not os.getenv("TAVILY_API_KEY"):
        return "Web search unavailable: TAVILY_API_KEY is not set. Use Wikipedia and fetch_webpage."
    if _tavily is None:
        from tavily import TavilyClient
        _tavily = TavilyClient()
    r = _tavily.search(query, max_results=5, search_depth="advanced", include_answer=True)
    lines = []
    if r.get("answer"):
        lines.append(f"Summary: {r['answer']}\n")
    for i, item in enumerate(r.get("results", []), 1):
        lines.append(f"[{i}] {item.get('title', '')}\n    URL: {item.get('url', '')}\n"
                     f"    {(item.get('content') or '')[:700]}")
    return "\n".join(lines) or "No results."


# ── Wikipedia (free, no key) ───────────────────────────────────────────────────
def wikipedia(query: str) -> str:
    """Return intro extracts of the top two Wikipedia articles for a query."""
    api = "https://en.wikipedia.org/w/api.php"
    hits = requests.get(api, params={
        "action": "query", "list": "search", "srsearch": query,
        "srlimit": 2, "format": "json",
    }, headers=HTTP_HEADERS, timeout=15).json()
    titles = [h["title"] for h in hits.get("query", {}).get("search", [])]
    if not titles:
        return "No Wikipedia article found."
    pages = requests.get(api, params={
        "action": "query", "prop": "extracts", "explaintext": 1, "exchars": 2000,
        "titles": "|".join(titles), "format": "json", "redirects": 1,
    }, headers=HTTP_HEADERS, timeout=15).json()
    out = []
    for p in pages.get("query", {}).get("pages", {}).values():
        url = "https://en.wikipedia.org/wiki/" + p["title"].replace(" ", "_")
        out.append(f"# {p['title']}\nURL: {url}\n{p.get('extract', '')}")
    return "\n\n".join(out)


# ── Webpage reader (Jina, free, no key) ────────────────────────────────────────
def fetch_webpage(url: str) -> str:
    """Fetch the readable text of a webpage."""
    url = url.strip()
    if not url.startswith(("http://", "https://")):
        return "Error: the URL must start with http:// or https://"
    try:
        r = requests.get(f"https://r.jina.ai/{url}",
                         headers={"Accept": "text/plain", "X-No-Cache": "true", **HTTP_HEADERS},
                         timeout=25)
    except requests.exceptions.Timeout:
        return "Error: request timed out."
    if r.status_code != 200:
        return f"Fetch failed: HTTP {r.status_code}"
    return r.text[:6000]


def get_current_date() -> str:
    return f"Today's date is {datetime.now().strftime('%B %d, %Y')}."


RESEARCH_TOOLS = [
    Tool("web_search",
         "Search the web for current information, statistics and sources on a "
         "query. Returns a summary and the top results with URLs. Use different "
         "angles across calls.",
         _obj(query={"type": "string", "description": "The search query"}),
         web_search),
    Tool("wikipedia",
         "Look up background, definitions and history on Wikipedia. Returns the "
         "intro of the top two matching articles.",
         _obj(query={"type": "string", "description": "Topic or term to look up"}),
         wikipedia),
    Tool("fetch_webpage",
         "Read the full text of a webpage, e.g. a promising URL from web_search.",
         _obj(url={"type": "string", "description": "Full URL starting with http:// or https://"}),
         fetch_webpage),
    Tool("get_current_date",
         "Return today's date, for time-sensitive content.",
         _obj(),
         get_current_date),
]
