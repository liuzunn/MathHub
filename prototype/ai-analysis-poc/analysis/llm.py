"""LLM 接入钩子（POC 阶段默认不联网）。

报告文字默认由确定性模板生成；这里定义统一接口，便于后续把同一份
result.json 交给大模型润色/总结，而统计数值仍完全由确定性引擎产生。

生产接入建议：
1. 在 ai-service 中新增 /internal/analysis/narrate 或复用 /internal/generate；
2. 把 build_llm_messages(result) 的结构化摘要作为上下文；
3. 强制要求模型只改写文字，不得新增/修改数值，输出需经 result.json 校验；
4. 模型失败或超时时回退到模板结论。
"""
from __future__ import annotations

import json
import os
from typing import Any, Protocol

SYSTEM_PROMPT = (
    "你是严谨的统计分析报告助手。你只根据给定的 JSON 统计结果撰写中文解释，"
    "不得修改、编造或新增任何数值、p 值、样本量或显著性判断；"
    "不得把相关写成因果；样本量小或假设不满足时要明确提示。"
    "输出 2-4 句纯文本，不要 Markdown。"
)


class ConclusionProvider(Protocol):
    """结论生成接口：返回 None 表示回退到模板结论。"""

    def conclusion(self, result: dict[str, Any]) -> str | None: ...


class TemplateProvider:
    """默认实现：使用引擎中已经生成的模板结论。"""

    def conclusion(self, result: dict[str, Any]) -> str | None:
        return None


class LLMProvider:
    """占位实现：读取环境变量但不实际调用，避免 POC 阶段误触发外部请求。

    ANALYSIS_LLM_URL 配置后，可在生产分支中实现 HTTP 调用；
    当前直接返回 None（回退模板），从而保证 demo 完全离线可复现。
    """

    def __init__(self, endpoint: str | None = None, model: str | None = None) -> None:
        self.endpoint = endpoint or os.getenv("ANALYSIS_LLM_URL", "")
        self.model = model or os.getenv("ANALYSIS_LLM_MODEL", "")

    @property
    def configured(self) -> bool:
        return bool(self.endpoint)

    def conclusion(self, result: dict[str, Any]) -> str | None:
        return None


def build_llm_messages(result: dict[str, Any]) -> list[dict[str, str]]:
    """把单个分析结果压缩为 LLM 提示词（供后续接入使用）。"""
    payload = {
        "method": result.get("method"),
        "method_label": result.get("method_label"),
        "title": result.get("title"),
        "n": result.get("n"),
        "statistics": result.get("statistics"),
        "tables": result.get("tables"),
        "template_conclusion": result.get("conclusion"),
        "warnings": result.get("warnings"),
    }
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "请用中文解释以下统计分析结果：\n" + json.dumps(payload, ensure_ascii=False)},
    ]


def compose_conclusion(result: dict[str, Any], provider: ConclusionProvider | None = None) -> str:
    """优先使用 LLM 提供方结论，失败/未配置时回退模板结论。"""
    if provider is not None:
        try:
            text = provider.conclusion(result)
            if text and text.strip():
                return text.strip()
        except Exception:  # noqa: BLE001 - LLM 失败不应影响确定性报告
            pass
    return str(result.get("conclusion") or "")
