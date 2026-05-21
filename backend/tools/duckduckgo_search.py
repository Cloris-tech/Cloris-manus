"""DuckDuckGo 搜索工具 — 直接爬取 DuckDuckGo HTML 版，无需 API Key。"""

from __future__ import annotations

import httpx
from bs4 import BeautifulSoup

from .registry import register_func

DDG_URL = "https://html.duckduckgo.com/html/"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8,zh;q=0.7",
}


async def duckduckgo_search(query: str) -> str:
    """请求 DuckDuckGo HTML 版搜索页面并解析结果，不需要任何 API Key。"""
    async with httpx.AsyncClient(
        timeout=30,
        headers=HEADERS,
        follow_redirects=True,
    ) as client:
        resp = await client.post(DDG_URL, data={"q": query})
        resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")

    results: list[dict[str, str]] = []

    for item in soup.select("div.result, div.web-result"):
        title_tag = item.select_one("a.result__a")
        if not title_tag:
            continue

        title = title_tag.get_text(strip=True)
        link = title_tag.get("href", "")

        snippet = ""
        snippet_tag = item.select_one("a.result__snippet") or item.select_one(
            "div.result__snippet"
        )
        if snippet_tag:
            snippet = snippet_tag.get_text(strip=True)

        if title:
            results.append({"title": title, "link": link, "snippet": snippet})

        if len(results) >= 8:
            break

    if not results:
        return f"DuckDuckGo 搜索 \"{query}\" 未找到相关结果。"

    parts: list[str] = []
    for i, r in enumerate(results, 1):
        line = f"[{i}] {r['title']}"
        if r["link"]:
            line += f"\n    链接: {r['link']}"
        if r["snippet"]:
            line += f"\n    摘要: {r['snippet'][:300]}"
        parts.append(line)

    return "\n\n".join(parts)


register_func("duckduckgo_search", duckduckgo_search)
