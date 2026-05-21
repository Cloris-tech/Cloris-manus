"""Bing 搜索工具 — 直接爬取 Bing 搜索结果页，无需 API Key。"""

from __future__ import annotations

import httpx
from bs4 import BeautifulSoup

from .registry import register_func

BING_URL = "https://www.bing.com/search"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8,zh;q=0.7",
}


async def bing_search(query: str) -> str:
    """直接请求 Bing 搜索页面并解析结果，不需要任何 API Key。"""
    params = {"q": query, "count": "10"}

    async with httpx.AsyncClient(
        timeout=30,
        headers=HEADERS,
        follow_redirects=True,
    ) as client:
        resp = await client.get(BING_URL, params=params)
        resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")

    results: list[dict[str, str]] = []

    for li in soup.select("li.b_algo"):
        title_tag = li.select_one("h2 a")
        if not title_tag:
            continue

        title = title_tag.get_text(strip=True)
        link = title_tag.get("href", "")

        snippet = ""
        snippet_tag = li.select_one("div.b_caption p") or li.select_one("p")
        if snippet_tag:
            snippet = snippet_tag.get_text(strip=True)

        if title:
            results.append({"title": title, "link": link, "snippet": snippet})

        if len(results) >= 8:
            break

    if not results:
        return f"Bing 搜索 \"{query}\" 未找到相关结果。"

    parts: list[str] = []
    for i, r in enumerate(results, 1):
        line = f"[{i}] {r['title']}"
        if r["link"]:
            line += f"\n    链接: {r['link']}"
        if r["snippet"]:
            line += f"\n    摘要: {r['snippet'][:300]}"
        parts.append(line)

    return "\n\n".join(parts)


register_func("bing_search", bing_search)
