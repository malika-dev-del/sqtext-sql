"""Web search (DuckDuckGo / Tavily) and URL reader."""
from __future__ import annotations
import os
import re

import requests
from bs4 import BeautifulSoup

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}
_MAX_PAGE_CHARS = 4_000
_REQUEST_TIMEOUT = 12


# ── Search ────────────────────────────────────────────────────────────────────

def web_search(query: str, max_results: int = 5) -> list[dict[str, str]]:
    """
    Return up to max_results results as {title, url, snippet}.
    Uses Tavily if TAVILY_API_KEY is set, otherwise falls back to DuckDuckGo.
    """
    key = os.environ.get("TAVILY_API_KEY", "")
    if key:
        return _tavily_search(query, max_results, key)
    return _ddg_search(query, max_results)


def _tavily_search(query: str, max_results: int, api_key: str) -> list[dict[str, str]]:
    payload = {
        "api_key": api_key,
        "query": query,
        "max_results": max_results,
        "search_depth": "basic",
    }
    resp = requests.post(
        "https://api.tavily.com/search",
        json=payload,
        timeout=_REQUEST_TIMEOUT,
    )
    resp.raise_for_status()
    data = resp.json()
    return [
        {
            "title": r.get("title", ""),
            "url": r.get("url", ""),
            "snippet": r.get("content", ""),
        }
        for r in data.get("results", [])
    ]


def _ddg_search(query: str, max_results: int) -> list[dict[str, str]]:
    from duckduckgo_search import DDGS
    results: list[dict[str, str]] = []
    with DDGS() as ddgs:
        for r in ddgs.text(query, max_results=max_results):
            results.append({
                "title": r.get("title", ""),
                "url": r.get("href", ""),
                "snippet": r.get("body", ""),
            })
    return results


# ── URL reader ────────────────────────────────────────────────────────────────

def read_url(url: str) -> dict[str, str]:
    """
    Fetch a URL and return the cleaned main text (capped at _MAX_PAGE_CHARS).
    Returns {"url", "content"} on success, {"url", "error"} on failure.
    """
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=_REQUEST_TIMEOUT)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "header", "aside", "noscript"]):
            tag.decompose()
        text = soup.get_text(separator="\n", strip=True)
        text = re.sub(r"\n{3,}", "\n\n", text)
        truncated = len(text) > _MAX_PAGE_CHARS
        return {
            "url": url,
            "content": text[:_MAX_PAGE_CHARS],
            "truncated": str(truncated),
        }
    except requests.RequestException as exc:
        return {"url": url, "error": str(exc)}
