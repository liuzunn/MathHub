"""LLM 结果解读（契约 B 最小版）与数字回查。

职责
----
把确定性统计引擎产出的 POC result 文档压缩成**紧凑的结果摘要**，交给本机
Ollama（复用 `app/main.py` 的 urllib 调用方式）生成中文解读，并对解读中的
数字做回查。统计数值本身始终由 engine 计算，本模块只负责文字与校验。

输入与隐私
----------
提示词只包含聚合信息：

* `summary`：title / n_analyses / n_tables / significant_findings；
* `dataset` 概况：n_rows / n_columns / missing_rate（附百分比表示，便于模型
  直接引用而无需换算）；
* 每个 result 的 method_label / title / conclusion / assumption_note / warnings。

**不传原始数据行，也不传 statistics 等全量统计明细**；长文本按 `MAX_FIELD_CHARS`
截断，findings 最多 `MAX_FINDINGS` 条，保证 prompt 紧凑。

降级约定（批 B 契约 §1.1）
-------------------------
* `AI_ANALYSIS_INTERPRET=0/false/off/no` 时关闭解读；
* Ollama 不可用 / 超时（30s）/ 空输出 / 响应非法 / 数字回查失败：返回
  `interpretation=None` + 具体 `interpretation_error`，**绝不抛异常、绝不影响
  统计结果与 HTTP 200**；
* 数字回查：从模型输出提取数字（支持千分位逗号、百分号、Unicode 负号、小数），
  归一化后必须能在输入 JSON 的数值集合中找到；任一未匹配即丢弃整段解读并返回
  `interpretation_error="number_backcheck_failed"`。

公开接口
--------
* `generate_interpretation(document) -> {"interpretation", "interpretation_error", "model"}`
* `append_interpretation(document) -> dict`（router 用：把三个顶层字段追加到 POC 文档）
* `build_narrative_input(document) -> dict`（紧凑 prompt 输入，便于审计/测试）
* `allowed_numbers(payload) -> set[str]` / `verify_numbers(text, payload) -> list[str]`
* `is_interpretation_enabled() -> bool`
"""
from __future__ import annotations

import json
import os
import re
import socket
import urllib.error
import urllib.request
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Iterable, List, Optional, Tuple

DEFAULT_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_CHAT_MODEL = "qwen2.5:7b"
TIMEOUT_SECONDS = 90.0  # first request may include model load; keep under the run endpoint budget

DISCLAIMER = "以上解读由 AI 生成，仅供参考，需人工核对"
INTERPRETATION_FIELDS = ("interpretation", "interpretation_error", "model")

MAX_FINDINGS = 12
MAX_FIELD_CHARS = 400
MAX_WARNINGS = 6

_DISABLED_VALUES = {"0", "false", "off", "no"}

SYSTEM_PROMPT = (
    "你是严谨的统计分析结果解读助手。输入是已经计算完成的分析结果摘要（JSON，"
    "只含聚合结果、结论与警告，不含原始数据行），你的任务是把这些结果转写为规范、"
    "克制的中文解读。\n"
    "必须遵守以下规则：\n"
    "1. 只能依据输入 JSON 中的内容，不得引入输入之外的变量、分组、方法或外部知识；\n"
    "2. 不得计算或编造任何数字：不得求和、求差、求比例、求百分比、做单位换算或补全输入中"
    "缺失的数字；引用数字时必须与输入完全一致，不得改变精度；\n"
    "3. 不得因果化：禁止使用“导致、造成、证明、必然、显著提高、显著改善”等表述；"
    "相关与回归结果必须说明“相关不等于因果”，横断面数据不能推断因果；\n"
    "4. 不得编造文献、作者、年份、期刊或引用，不得添加参考文献；\n"
    "5. 显著性表述必须与输入中的 p 值或结论一致；假设不满足、样本量小或存在警告时须如实提示；\n"
    "6. 只输出简体中文纯文本，共 3–6 段，段落之间用空行分隔；不要 Markdown、标题、列表或编号；\n"
    "7. 在最后一段末尾另起一行，原样输出固定声明：" + DISCLAIMER
)


# ---------------------------------------------------------------------------
# 开关与配置（每次调用时读取，便于测试与运行期调整）
# ---------------------------------------------------------------------------
def is_interpretation_enabled() -> bool:
    """AI 解读开关：默认开启，AI_ANALYSIS_INTERPRET=0/false/off/no 时关闭。"""
    raw = os.getenv("AI_ANALYSIS_INTERPRET")
    if raw is None:
        return True
    return raw.strip().lower() not in _DISABLED_VALUES


def _ollama_base_url() -> str:
    return (os.getenv("OLLAMA_BASE_URL") or DEFAULT_BASE_URL).strip().rstrip("/") or DEFAULT_BASE_URL


def _ollama_chat_model() -> str:
    return (os.getenv("OLLAMA_CHAT_MODEL") or DEFAULT_CHAT_MODEL).strip() or DEFAULT_CHAT_MODEL


# ---------------------------------------------------------------------------
# 紧凑 prompt 输入
# ---------------------------------------------------------------------------
def _clip_text(value: Any, limit: int = MAX_FIELD_CHARS) -> str:
    text = str(value or "").strip()
    if len(text) <= limit:
        return text
    return text[: max(limit - 1, 0)].rstrip() + "…"


def _clip_list(values: Any, *, limit: int, item_chars: int) -> List[str]:
    if not isinstance(values, (list, tuple)):
        return []
    return [_clip_text(item, item_chars) for item in values[:limit] if str(item or "").strip()]


def build_narrative_input(document: Any) -> Dict[str, Any]:
    """把 POC result 文档压缩为 LLM 提示词输入（只含聚合结果，不含原始行）。"""
    document = document if isinstance(document, dict) else {}
    summary = document.get("summary") if isinstance(document.get("summary"), dict) else {}
    dataset = document.get("dataset") if isinstance(document.get("dataset"), dict) else {}

    dataset_payload: Dict[str, Any] = {
        "n_rows": dataset.get("n_rows"),
        "n_columns": dataset.get("n_columns"),
        "missing_rate": dataset.get("missing_rate"),
    }
    missing_rate = dataset.get("missing_rate")
    if isinstance(missing_rate, (int, float)) and not isinstance(missing_rate, bool):
        # 同时给出百分比，模型可直接引用而无需自行换算（数字回查只做归一化比较）。
        dataset_payload["missing_rate_percent"] = round(float(missing_rate) * 100, 2)

    results: List[Dict[str, Any]] = []
    raw_results = document.get("results")
    if isinstance(raw_results, (list, tuple)):
        for result in raw_results:
            if not isinstance(result, dict):
                continue
            results.append(
                {
                    "method_label": _clip_text(result.get("method_label"), 100),
                    "title": _clip_text(result.get("title"), 200),
                    "conclusion": _clip_text(result.get("conclusion")),
                    "assumption_note": _clip_text(result.get("assumption_note")),
                    "warnings": _clip_list(result.get("warnings"), limit=MAX_WARNINGS, item_chars=200),
                }
            )

    return {
        "summary": {
            "title": _clip_text(summary.get("title"), 200),
            "n_analyses": summary.get("n_analyses"),
            "n_tables": summary.get("n_tables"),
            "significant_findings": _clip_list(
                summary.get("significant_findings"), limit=MAX_FINDINGS, item_chars=MAX_FIELD_CHARS
            ),
        },
        "dataset": dataset_payload,
        "results": results,
    }


def build_messages(payload: Dict[str, Any]) -> List[Dict[str, str]]:
    """构造 Ollama /api/chat 的 messages（system + user）。"""
    compact_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), default=str)
    user = (
        "【结果摘要（唯一数字来源，JSON）】\n"
        + compact_json
        + "\n\n请按系统要求撰写 3–6 段中文解读，并在最后一行的末尾原样输出固定声明。"
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]


# ---------------------------------------------------------------------------
# 数字提取、归一化与回查（NBC L1 最小版）
# ---------------------------------------------------------------------------
# 全角数字/百分号/负号 + Unicode 负号（U+2212）/全角连字符（U+FF0D）统一为 ASCII。
_FULLWIDTH_TRANS = str.maketrans("０１２３４５６７８９，％－−", "0123456789,%-" + "-")

# 支持：千分位逗号、小数、正负号（Unicode 负号先归一为 ASCII）。
# 有符号分支要求符号前不是数字，避免把范围（如 3-6）里的 -6 误判为负数；
# 无符号分支要求数字前不是字母/下划线/小数点，避免匹配编号（如 Q1）或小数尾巴。
_NUMBER_RE = re.compile(
    r"(?<!\d)[+-]\d{1,3}(?:,\d{3})+(?:\.\d+)?"
    r"|(?<!\d)[+-]\d+(?:\.\d+)?"
    r"|(?<![\w.])\d{1,3}(?:,\d{3})+(?:\.\d+)?"
    r"|(?<![\w.])\d+(?:\.\d+)?"
)


def _normalize_characters(text: str) -> str:
    return str(text).translate(_FULLWIDTH_TRANS)


def extract_number_tokens(text: str) -> List[str]:
    """提取文本中的数字 token（保留原始符号/千分位，百分号不属于 token）。"""
    if not isinstance(text, str) or not text:
        return []
    return [match.group(0) for match in _NUMBER_RE.finditer(_normalize_characters(text))]


def canonical_number(token: str) -> Optional[str]:
    """把数字 token 归一化为可比较的十进制字符串；非法返回 None。

    规则：去掉千分位逗号、Unicode 负号归一、去掉尾零（176.0 == 176），保留符号。
    """
    cleaned = _normalize_characters(str(token)).replace(",", "").strip()
    try:
        number = Decimal(cleaned)
    except (InvalidOperation, ValueError, TypeError):
        return None
    if not number.is_finite():
        return None
    formatted = format(number.normalize(), "f")
    if "." in formatted:
        formatted = formatted.rstrip("0").rstrip(".")
    if formatted in {"-0", ""}:
        formatted = "0"
    return formatted


def _collect_numbers(value: Any, numbers: set) -> None:
    if isinstance(value, bool):
        return
    if isinstance(value, (int, float)):
        canonical = canonical_number(str(value))
        if canonical is not None:
            numbers.add(canonical)
        return
    if isinstance(value, str):
        for token in extract_number_tokens(value):
            canonical = canonical_number(token)
            if canonical is not None:
                numbers.add(canonical)
        return
    if isinstance(value, dict):
        for item in value.values():
            _collect_numbers(item, numbers)
        return
    if isinstance(value, (list, tuple)):
        for item in value:
            _collect_numbers(item, numbers)


def allowed_numbers(payload: Any) -> set:
    """收集 prompt 输入 JSON 中的数值集合（数值叶子 + 文本中的数字）。"""
    numbers: set = set()
    _collect_numbers(payload, numbers)
    return numbers


def find_unmatched_numbers(text: str, allowed: Iterable[str]) -> List[str]:
    """返回文本中无法在允许集合里找到的数字 token（原样返回，便于日志）。"""
    allowed_set = set(allowed)
    unmatched: List[str] = []
    for token in extract_number_tokens(text):
        canonical = canonical_number(token)
        if canonical is None or canonical not in allowed_set:
            unmatched.append(token)
    return unmatched


def verify_numbers(text: str, payload: Any) -> List[str]:
    """数字回查：未匹配 token 列表，空列表表示通过。"""
    return find_unmatched_numbers(text, allowed_numbers(payload))


# ---------------------------------------------------------------------------
# Ollama 调用
# ---------------------------------------------------------------------------
class OllamaCallError(RuntimeError):
    """Ollama 调用失败；code 作为 interpretation_error 返回。"""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _ollama_chat(messages: List[Dict[str, str]], *, timeout: float = TIMEOUT_SECONDS) -> Tuple[str, str]:
    """调用 Ollama /api/chat，返回 (content, model)；失败抛 OllamaCallError。"""
    base_url = _ollama_base_url()
    model = _ollama_chat_model()
    payload = json.dumps(
        {
            "model": model,
            "stream": False,
            "messages": messages,
            # Bound generation so one interpretation stays within the run budget.
            "options": {"temperature": 0.2, "num_predict": 420},
        },
        ensure_ascii=False,
    ).encode("utf-8")
    request = urllib.request.Request(
        f"{base_url}/api/chat",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        raise OllamaCallError("ollama_unavailable") from exc
    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", None)
        if isinstance(reason, (TimeoutError, socket.timeout)):
            raise OllamaCallError("ollama_timeout") from exc
        raise OllamaCallError("ollama_unavailable") from exc
    except (TimeoutError, socket.timeout) as exc:
        raise OllamaCallError("ollama_timeout") from exc
    except OSError as exc:
        raise OllamaCallError("ollama_unavailable") from exc

    try:
        body = json.loads(raw)
    except (TypeError, ValueError) as exc:
        raise OllamaCallError("ollama_invalid_response") from exc
    if not isinstance(body, dict):
        raise OllamaCallError("ollama_invalid_response")
    message = body.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if content is None:
        content = body.get("response")  # 兼容 /api/generate 风格响应
    if content is None:
        raise OllamaCallError("ollama_invalid_response")
    model_name = str(body.get("model") or model)
    return str(content).strip(), model_name


# ---------------------------------------------------------------------------
# 输出清洗与降级
# ---------------------------------------------------------------------------
_DISCLAIMER_RE = re.compile(
    r"以上解读由\s*AI\s*生成[，,。.]?\s*仅供参考[，,。.]?\s*需人工核对[。.]?",
    re.IGNORECASE,
)


def _clean_interpretation(content: str) -> str:
    """清洗模型输出：去掉代码围栏与重复声明，末尾统一追加一次固定声明。"""
    text = content.strip()
    if text.startswith("```"):
        text = "\n".join(line for line in text.splitlines() if not line.strip().startswith("```")).strip()
    body = _DISCLAIMER_RE.sub("", text).strip()
    if not body:
        return ""
    return body + "\n\n" + DISCLAIMER


def _result(interpretation: Optional[str], error: Optional[str], model: Optional[str] = None) -> Dict[str, Any]:
    return {"interpretation": interpretation, "interpretation_error": error, "model": model}


def generate_interpretation(document: Any) -> Dict[str, Any]:
    """生成 AI 解读；任何失败都降级为 interpretation=None + interpretation_error。

    返回 {"interpretation": str|None, "interpretation_error": str|None, "model": str|None}。
    """
    if not is_interpretation_enabled():
        return _result(None, "interpretation_disabled")

    try:
        payload = build_narrative_input(document)
        messages = build_messages(payload)
    except Exception:  # noqa: BLE001 - 构造 prompt 失败也必须降级
        return _result(None, "narrative_input_invalid")

    try:
        content, model_name = _ollama_chat(messages)
    except OllamaCallError as exc:
        return _result(None, exc.code)
    except Exception:  # noqa: BLE001 - LLM 失败不得影响统计结果
        return _result(None, "ollama_unavailable")

    if not content.strip():
        return _result(None, "empty_output")
    interpretation = _clean_interpretation(content)
    if not interpretation:
        return _result(None, "empty_output")

    unmatched = find_unmatched_numbers(interpretation, allowed_numbers(payload))
    if unmatched:
        return _result(None, "number_backcheck_failed")
    return _result(interpretation, None, model_name)


def append_interpretation(document: Dict[str, Any]) -> Dict[str, Any]:
    """在 POC result 文档上追加批 B 顶层字段（原地修改并返回）。

    统计字段保持原样；解读失败只追加 null 字段，不改变 HTTP 语义。
    """
    if not isinstance(document, dict):
        return document
    if not is_interpretation_enabled():
        document["interpretation"] = None
        document["interpretation_error"] = None
        document["model"] = None
        return document
    try:
        outcome = generate_interpretation(document)
    except Exception:  # noqa: BLE001 - 双保险：解读绝不影响统计结果
        outcome = _result(None, "interpretation_failed")
    for field in INTERPRETATION_FIELDS:
        document[field] = outcome.get(field)
    return document
