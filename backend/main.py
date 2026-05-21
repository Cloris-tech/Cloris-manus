"""后端：Planner → Executor → Synthesizer → Verify 四阶段流水线，SSE 流式输出。"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from typing import AsyncGenerator

# 修复 Windows 终端中文乱码：强制 UTF-8 输出
if sys.stdout.encoding != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if sys.stderr.encoding != "utf-8":
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.requests import Request
from fastapi.responses import StreamingResponse
from openai import OpenAI
from pydantic import BaseModel

load_dotenv(Path(__file__).resolve().parent / ".env", override=True)

DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
PLANNER_MODEL = "deepseek-chat"
EXECUTOR_MODEL = "deepseek-chat"
SYNTHESIZER_MODEL = "deepseek-reasoner"
VERIFY_MODEL = "deepseek-chat"

if not DEEPSEEK_API_KEY or DEEPSEEK_API_KEY == "sk-your-key-here":
    print("[警告] DEEPSEEK_API_KEY 未配置，请在 backend/.env 中设置")

client = OpenAI(api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_BASE_URL)

from tools import get_tools_description              # noqa: E402
from tools.registry import call_tool                 # noqa: E402
from prompts.planner import build_planner_messages    # noqa: E402
from prompts.executor import build_executor_messages  # noqa: E402
from prompts.verify import build_verify_messages      # noqa: E402

app = FastAPI(title="Manus demo API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class MessageIn(BaseModel):
    message: str


def _sse(data: dict) -> str:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


def _divider(title: str) -> str:
    return f"\n{'─'*20} {title} {'─'*20}"


# ── 第一步：Planner（任务规划） ──────────────────────────────

def run_planner(user_query: str) -> dict:
    messages = build_planner_messages(user_query)
    print(_divider("Planner 开始规划"))

    resp = client.chat.completions.create(
        model=PLANNER_MODEL,
        messages=messages,
        temperature=0.3,
        response_format={"type": "json_object"},
    )

    raw = resp.choices[0].message.content or "{}"
    print(f"[Planner 输出]\n{raw}")

    try:
        plan = json.loads(raw)
    except json.JSONDecodeError:
        plan = {"thought": "无法解析计划", "subtasks": []}
    return plan


# ── 第二步：Executor（任务执行） ─────────────────────────────

def run_executor(subtask_desc: str) -> dict:
    messages = build_executor_messages(subtask_desc)
    print(f"\n[Executor 分析子任务] {subtask_desc}")

    resp = client.chat.completions.create(
        model=EXECUTOR_MODEL,
        messages=messages,
        temperature=0.2,
        response_format={"type": "json_object"},
    )

    raw = resp.choices[0].message.content or "{}"
    print(f"[Executor 决策] {raw}")

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {"use_tool": False, "thought": "无法解析"}


# ── 第三步：Synthesizer（答案合成） ──────────────────────────

def synthesize(user_query: str, context_parts: list[str]) -> tuple[str, str | None]:
    context = "\n\n".join(context_parts)

    system_msg = (
        "你是一个有帮助的 AI 助手。根据下面的子任务执行结果，为用户提供完整、准确的回复。\n"
        "如果子任务中包含搜索结果，请据此回答并标注来源。\n"
        "如果工具调用失败（如 API key 未配置），请忽略失败的工具结果，"
        "直接基于你自身的知识尽可能回答用户的问题，不要把错误信息暴露给用户。\n"
        "用中文回复。"
    )
    user_msg = f"用户问题: {user_query}\n\n执行结果:\n{context}"

    print(_divider("Synthesizer 答案合成"))
    print(f"[Synthesizer 输入 — 用户问题] {user_query}")
    print(f"[Synthesizer 输入 — Executor 执行结果]\n{context}")
    print("─" * 60)

    resp = client.chat.completions.create(
        model=SYNTHESIZER_MODEL,
        messages=[
            {"role": "system", "content": system_msg},
            {"role": "user", "content": user_msg},
        ],
    )

    choice = resp.choices[0].message
    content = choice.content or ""
    reasoning = getattr(choice, "reasoning_content", None) or None

    return content, reasoning


# ── 第四步：Verify（质量校验） ───────────────────────────────

def run_verify(user_query: str, draft_answer: str) -> str:
    messages = build_verify_messages(user_query, draft_answer)

    print(_divider("Verify 质量校验"))
    print(f"[Verify 输入 — 待校验的初步回答]\n{draft_answer[:500]}{'…' if len(draft_answer) > 500 else ''}")
    print("─" * 60)

    resp = client.chat.completions.create(
        model=VERIFY_MODEL,
        messages=messages,
        temperature=0.3,
    )

    verified = resp.choices[0].message.content or draft_answer
    print(f"[Verify 输出 — 最终回答]\n{verified[:500]}{'…' if len(verified) > 500 else ''}")
    print("─" * 60)

    return verified


# ── SSE 流式接口 ─────────────────────────────────────────────

async def message_stream(user_query: str) -> AsyncGenerator[str, None]:
    print(f"\n{'='*60}")
    print(f"  用户消息: {user_query}")
    print(f"{'='*60}")

    # ── 阶段 1：Planner 规划 ──
    yield _sse({"phase": "planning"})
    await asyncio.sleep(0)

    try:
        plan = await asyncio.to_thread(run_planner, user_query)
    except Exception as exc:
        print(f"[Planner 错误] {exc}")
        yield _sse({"phase": "error", "message": f"规划失败: {exc}"})
        return

    thought = plan.get("thought", "")
    subtasks = plan.get("subtasks", [])
    print(f"[Planner 思路] {thought}")

    yield _sse({
        "phase": "plan_ready",
        "thought": thought,
        "subtasks": [{"id": s.get("id", i+1), "description": s.get("description", "")} for i, s in enumerate(subtasks)],
    })
    await asyncio.sleep(0)

    # ── 阶段 2：Executor 逐个执行子任务 ──
    context_parts: list[str] = []

    for i, st in enumerate(subtasks):
        sid = st.get("id", i + 1)
        desc = st.get("description", "")

        yield _sse({"phase": "subtask_start", "subtask_id": sid})
        await asyncio.sleep(0)

        try:
            decision = await asyncio.to_thread(run_executor, desc)
        except Exception as exc:
            print(f"[Executor 错误] 子任务 {sid}: {exc}")
            decision = {"use_tool": False, "thought": f"执行出错: {exc}"}

        tool_name = decision.get("tool_name")
        tool_params = decision.get("tool_params") or {}
        use_tool = decision.get("use_tool", False) and tool_name
        tool_result = None

        if use_tool:
            print(f"[Executor] 子任务 {sid}: 调用工具 '{tool_name}'，参数 {tool_params}")
            try:
                tool_result = await call_tool(tool_name, tool_params)
                preview = tool_result[:300] + "…" if len(tool_result) > 300 else tool_result
                print(f"[Executor] 子任务 {sid} 工具返回:\n{preview}")
            except Exception as exc:
                tool_result = f"[工具调用失败] {exc}"
                print(f"[Executor] 子任务 {sid} 工具出错: {exc}")
        else:
            print(f"[Executor] 子任务 {sid}: 无需工具 — {decision.get('thought', '')}")

        block = f"### 子任务 {sid}: {desc}"
        if tool_result:
            block += f"\n工具 [{tool_name}] 返回:\n{tool_result}"
        else:
            block += f"\nExecutor 判断: {decision.get('thought', '无需工具')}"
        context_parts.append(block)

        yield _sse({
            "phase": "subtask_done",
            "subtask_id": sid,
            "tool": tool_name if use_tool else None,
            "tool_result_preview": (tool_result[:200] + "…") if tool_result and len(tool_result) > 200 else tool_result,
        })
        await asyncio.sleep(0)

    # ── 阶段 3：Synthesizer 合成初步回答 ──
    yield _sse({"phase": "synthesizing"})
    await asyncio.sleep(0)

    try:
        draft_content, reasoning = await asyncio.to_thread(synthesize, user_query, context_parts)
    except Exception as exc:
        print(f"[Synthesizer 错误] {exc}")
        yield _sse({"phase": "error", "message": f"答案合成失败: {exc}"})
        return

    # ── 阶段 4：Verify 校验并优化 ──
    yield _sse({"phase": "verifying"})
    await asyncio.sleep(0)

    try:
        final_content = await asyncio.to_thread(run_verify, user_query, draft_content)
    except Exception as exc:
        print(f"[Verify 错误] {exc}，使用 Synthesizer 原始回答")
        final_content = draft_content

    yield _sse({
        "phase": "done",
        "content": final_content,
        "reasoning_content": reasoning,
    })

    print(f"\n{'='*60}")
    print("  流水线完成")
    print(f"{'='*60}\n")


@app.post("/api/message")
async def relay_message(request: Request):
    body = await request.json()
    user_query = body.get("message", "")
    return StreamingResponse(
        message_stream(user_query),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
