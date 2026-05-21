"""百度搜索工具 — 直接爬取百度搜索结果页，无需 API Key。"""

from __future__ import annotations

import httpx
from bs4 import BeautifulSoup

from .registry import register_func

BAIDU_URL = "https://www.baidu.com/s"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Referer": "https://www.baidu.com/",
}


async def baidu_search(query: str) -> str:
    """直接请求百度搜索页面并解析结果，不需要任何 API Key。"""
    params = {"wd": query, "rn": "10", "ie": "utf-8"}

    async with httpx.AsyncClient(
        timeout=30,
        headers=HEADERS,
        follow_redirects=True,
    ) as client:
        resp = await client.get(BAIDU_URL, params=params)
        resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")

    results: list[dict[str, str]] = []

    for item in soup.select("div.result, div.c-container"):
        title_tag = item.select_one("h3 a")
        if not title_tag:
            continue

        title = title_tag.get_text(strip=True)
        link = title_tag.get("href", "")

        snippet = ""
        for sel in [
            "span.content-right_8Zs40",
            "div.c-abstract",
            "div.c-span-last span",
            "span.c-color-text",
        ]:
            tag = item.select_one(sel)
            if tag:
                snippet = tag.get_text(strip=True)
                break

        if not snippet:
            abs_tag = item.find("span", class_=lambda c: c and "content" in c)
            if abs_tag:
                snippet = abs_tag.get_text(strip=True)

        if title:
            results.append({"title": title, "link": link, "snippet": snippet})

        if len(results) >= 8:
            break

    if not results:
        return f"百度搜索 \"{query}\" 未找到相关结果。"

    parts: list[str] = []
    for i, r in enumerate(results, 1):
        line = f"[{i}] {r['title']}"
        if r["link"]:
            line += f"\n    链接: {r['link']}"
        if r["snippet"]:
            line += f"\n    摘要: {r['snippet'][:300]}"
        parts.append(line)

    return "\n\n".join(parts)


register_func("baidu_search", baidu_search)
