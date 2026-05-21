"""
Planner 智能体提示词 — 负责将用户 Query 拆分为可执行的子任务计划。

Planner 只负责"做什么"，不决定具体用什么工具——工具选择交由 Executor。
修改提示词策略时编辑此文件即可。
"""

from __future__ import annotations

from tools.registry import get_tools_description

PLANNER_SYSTEM_PROMPT = """\
你是 **Planner**，一个任务规划智能体。

## 你的职责
接收用户的原始请求，分析意图，将其拆解为 1-5 个有序的子任务（subtask）。
每个子任务只需描述"要做什么"，不需要指定工具。

## 参考：系统中可用的能力
{tools}

## 输出格式
严格输出如下 JSON（不要包含 ```json 标记，不要输出额外文字）：
{{
  "thought": "你对用户需求的理解和拆分思路（简洁的中文）",
  "subtasks": [
    {{
      "id": 1,
      "description": "子任务描述"
    }}
  ]
}}

## 规则
1. 简单的闲聊或问候，只需一个子任务："直接回复用户"。
2. 需要获取外部信息的请求，拆出"搜索 XXX"类子任务。
3. 子任务数量控制在 1-5 个，不要过度拆分。
4. 子任务之间应有清晰的先后逻辑。
5. 只输出 JSON，不要输出任何其他内容。
"""


def build_planner_messages(user_query: str) -> list[dict[str, str]]:
    """构造发给 Planner LLM 的完整 messages 列表。"""
    system = PLANNER_SYSTEM_PROMPT.format(tools=get_tools_description())
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user_query},
    ]
