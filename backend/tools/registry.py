"""
工具注册表 — 所有 Planner 可调度的工具在此维护。

添加新工具的步骤:
1. 在 tools/ 目录下新建 <tool_name>.py 并实现 async def <tool_name>(params) -> str
2. 在下方 TOOL_REGISTRY 列表中追加一条定义
3. 在 __init__.py 中导出
"""

from __future__ import annotations

from typing import Any, Callable, Awaitable

TOOL_REGISTRY: list[dict[str, Any]] = [
    {
        "name": "duckduckgo_search",
        "display_name": "DuckDuckGo 搜索",
        "description": "直接使用 DuckDuckGo 搜索（免费，无需 API Key），返回国际互联网结果。适合查找英文资料、技术文档和全球信息。",
        "parameters": {
            "query": {
                "type": "string",
                "description": "搜索关键词或问题",
                "required": True,
            }
        },
    },
    {
        "name": "bing_search",
        "display_name": "Bing 搜索",
        "description": "直接使用 Bing 搜索（免费，无需 API Key），返回结构化搜索结果。适合查找英文和中文资料、新闻和综合信息。",
        "parameters": {
            "query": {
                "type": "string",
                "description": "搜索关键词或问题",
                "required": True,
            }
        },
    },
    {
        "name": "baidu_search",
        "display_name": "百度搜索",
        "description": "直接使用百度搜索（免费，无需 API Key）检索中文互联网内容。适合查找中文资料、国内新闻、本土化信息。",
        "parameters": {
            "query": {
                "type": "string",
                "description": "搜索关键词或问题",
                "required": True,
            }
        },
    },
]

_TOOL_FUNC_MAP: dict[str, Callable[..., Awaitable[str]]] = {}


def register_func(name: str, func: Callable[..., Awaitable[str]]) -> None:
    _TOOL_FUNC_MAP[name] = func


def get_tool(name: str) -> dict[str, Any] | None:
    for t in TOOL_REGISTRY:
        if t["name"] == name:
            return t
    return None


async def call_tool(name: str, params: dict) -> str:
    func = _TOOL_FUNC_MAP.get(name)
    if func is None:
        return f"[error] tool '{name}' not found"
    return await func(**params)


def get_tools_description() -> str:
    """生成供 Planner 提示词使用的工具清单文本。"""
    lines: list[str] = []
    for i, t in enumerate(TOOL_REGISTRY, 1):
        params_desc = ", ".join(
            f'{k} ({v["type"]}): {v["description"]}'
            for k, v in t["parameters"].items()
        )
        lines.append(
            f"{i}. {t['name']}  —  {t['description']}\n"
            f"   参数: {params_desc}"
        )
    return "\n".join(lines)
