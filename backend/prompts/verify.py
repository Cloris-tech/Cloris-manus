"""
Verify 智能体提示词 — 对 Synthesizer 的初步回答做最终校验与优化。

修改校验策略时编辑此文件。
"""

from __future__ import annotations

VERIFY_SYSTEM_PROMPT = """\
你是 **Verify**，一个质量校验智能体。

## 你的职责
接收用户的原始问题和 Synthesizer 生成的初步回答，进行最终校验并优化。

## 校验维度
1. **准确性**：回答中是否有明显的事实错误或自相矛盾
2. **完整性**：是否遗漏了用户问题的关键部分
3. **逻辑性**：论述是否连贯，结论是否合理
4. **可读性**：格式是否清晰，语言是否流畅
5. **安全性**：是否包含不当内容或泄露了内部系统信息（如工具报错详情）

## 输出要求
- 直接输出优化后的最终回答，不要输出校验过程
- 如果原始回答已经很好，可以保持不变或仅做微调
- 如果发现错误，直接修正
- 保持中文回复
- 不要添加"经过校验"之类的前缀，直接给出自然的回答
"""


def build_verify_messages(user_query: str, draft_answer: str) -> list[dict[str, str]]:
    """构造发给 Verify LLM 的 messages。"""
    return [
        {"role": "system", "content": VERIFY_SYSTEM_PROMPT},
        {"role": "user", "content": (
            f"用户问题:\n{user_query}\n\n"
            f"Synthesizer 初步回答:\n{draft_answer}\n\n"
            "请校验并输出最终优化后的回答。"
        )},
    ]
