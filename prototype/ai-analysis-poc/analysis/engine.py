"""分析引擎：profile → plan → compute，组装 result.json 文档。"""
from __future__ import annotations

import math
import platform
from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd

from . import __version__, distributions
from .formatting import format_p, p_cell, p_statement, stars
from .planner import build_plan
from .profiling import build_profile
from .stat_methods import METHOD_DESCRIPTIONS, METHOD_FUNCTIONS, METHOD_LABELS

SCHEMA_VERSION = "mathhub.analysis.result/1.0"
TOOL_NAME = "mathhub-ai-analysis-poc"

STATIC_LIMITATIONS = [
    "本原型完全使用 Python（numpy/pandas），不依赖 scipy/statsmodels；分布函数与 Shapiro-Wilk 为自实现并经 scipy 交叉校验，但生产环境仍建议使用成熟统计库复核关键结论。",
    "未实现探索性因子分析（EFA）、验证性因子分析、中介/调节效应、多层模型、生存分析等高级方法；信效度仅覆盖 Cronbach's α、KMO 与 Bartlett。",
    "仅支持单个数据表（CSV 或 XLSX 的单个工作表），不支持多表关联、合并多份问卷或复杂抽样设计。",
    "差异检验未做事后多重比较（如 Tukey HSD/LSD），多组比较结论需另行校正 α；相关与回归未做 FDR/多重检验校正。",
    "缺失值采用分析内可用样本（listwise/pairwise）处理，未做多重插补；缺失机制若为非随机缺失，结果可能有偏。",
    "横断面观察数据只能说明关联，不能据此推断因果关系；回归结果依赖模型设定与变量选择。",
    "报告文字由确定性模板生成，LLM 接入后必须人工复核，且不得修改任何统计数值。",
    "样本量较小时（每组 N<30）检验功效有限，p 值接近 0.05 的结论应谨慎解释。",
]


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        number = float(value)
        return None if math.isnan(number) or math.isinf(number) else number
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, float):
        return None if math.isnan(value) or math.isinf(value) else value
    if isinstance(value, (pd.Timestamp, datetime)):
        return value.isoformat()
    return value


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _findings(results: list[dict[str, Any]]) -> list[str]:
    lines: list[str] = []
    for result in results:
        stats = result.get("statistics") or {}
        method = result.get("method")
        title = result.get("title")
        if method == "reliability":
            for name, scale in (stats.get("scales") or {}).items():
                alpha = scale.get("alpha", float("nan"))
                if not math.isnan(alpha):
                    level = "达到可接受水平" if alpha >= 0.7 else "偏低，需修订"
                    lines.append(f"{name}量表 Cronbach's α={alpha:.3f}，内部一致性{level}。")
        elif method == "kmo_bartlett":
            if stats.get("bartlett_p", 1) < 0.05:
                lines.append(
                    f"KMO={stats['kmo']:.3f}，Bartlett 球形检验 {p_statement(stats['bartlett_p'])}，"
                    "题项间存在共同变异，适合进一步因子分析。"
                )
        elif method in {"independent_t_test", "mann_whitney", "one_way_anova", "kruskal_wallis",
                        "paired_t_test", "chi_square"}:
            p = stats.get("chosen_p", stats.get("p"))
            if p is not None and p < 0.05:
                lines.append(f"{title}：{p_statement(p)}，达到显著水平。")
        elif method == "correlation":
            significant = [item for item in stats.get("pairs", []) if item.get("pearson_p", 1) < 0.05]
            if significant:
                strongest = max(significant, key=lambda item: abs(item.get("pearson_r", 0)))
                lines.append(
                    f"{strongest['x']}与{strongest['y']}显著相关（r={strongest['pearson_r']:.3f}，"
                    f"{p_statement(strongest['pearson_p'])}）。"
                )
        elif method in {"ols_simple", "ols_multiple"}:
            if stats.get("f_p", 1) < 0.05:
                lines.append(
                    f"{title}整体显著（F({stats['df_model']}, {stats['df_resid']})={stats['f']:.3f}，"
                    f"R²={stats['r2']:.3f}，{p_statement(stats['f_p'])}）。"
                )
        elif method == "normality":
            abnormal = [name for name, item in (stats.get("variables") or {}).items() if not item.get("normal")]
            if abnormal:
                lines.append("Shapiro-Wilk 检验提示以下变量显著偏离正态：" + "、".join(abnormal) + "，相关分析宜采用非参数方法。")
    return lines[:12]


def _dynamic_limitations(document: dict[str, Any], profile: dict[str, Any]) -> list[str]:
    limitations: list[str] = []
    n_rows = profile["n_rows"]
    limitations.append(f"有效样本 N={n_rows}，样本来自单一数据集，外推需谨慎。")
    if n_rows < 30:
        limitations.append("样本量小于 30，多数参数检验仅具探索性意义。")
    if profile.get("missing_rate", 0) > 0.05:
        limitations.append(f"数据整体缺失率 {profile['missing_rate']:.1%}，缺失值处理方式可能影响结果。")
    skipped = [item for item in document.get("plan", {}).get("items", []) if item.get("skipped")]
    if skipped:
        limitations.append("以下分析因数据条件不满足被跳过：" + "、".join(item["method_label"] for item in skipped) + "。")
    return limitations


def run_analysis(
    frame: pd.DataFrame,
    options: dict[str, Any] | None = None,
    source: dict[str, Any] | None = None,
    title: str | None = None,
) -> dict[str, Any]:
    """执行完整分析，返回 result.json 文档（不写文件）。"""
    options = dict(options or {})
    source = dict(source or {})
    profile = build_profile(frame, options)
    plan = build_plan(profile, options)
    context = {
        "profile": profile,
        "profile_map": {variable["name"]: variable for variable in profile["variables"]},
        "level_orders": options.get("level_orders") or {},
        "scales": options.get("scales") or [],
    }
    results: list[dict[str, Any]] = []
    for item in plan["items"]:
        method = item["method"]
        function = METHOD_FUNCTIONS[method]
        result = function(frame, item["spec"], context)
        result["id"] = item["id"]
        result["title"] = item["title"] or result.get("title") or METHOD_LABELS[method]
        result["method_description"] = METHOD_DESCRIPTIONS.get(method, "")
        result["plan_rationale"] = item.get("rationale", "")
        results.append(result)

    # 全局表号 + 表格编号
    table_number = 0
    for result in results:
        for table_item in result.get("tables", []):
            table_number += 1
            table_item["number"] = table_number
            table_item["caption"] = f"表 {table_number}  {table_item.get('caption', '')}"

    warnings: list[str] = []
    for message in (source.get("warnings") or []):
        warnings.append(message)
    warnings.extend(profile.get("warnings") or [])
    for result in results:
        warnings.extend(result.get("warnings") or [])

    report_options = options.get("report") or {}
    report_title = title or report_options.get("title") or (
        f"{source.get('filename', '数据')} 智能数据分析报告"
    )
    generated_at = _now_iso()
    document: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "meta": {
            "generated_at": generated_at,
            "tool": {"name": TOOL_NAME, "version": __version__},
            "engine": "pure-python deterministic statistics",
            "input": source,
            "options": _json_safe(options),
            "warnings": warnings,
        },
        "dataset": {
            "n_rows": profile["n_rows"],
            "n_columns": profile["n_columns"],
            "n_complete_rows": profile["n_complete_rows"],
            "missing_cells": profile["missing_cells"],
            "missing_rate": profile["missing_rate"],
            "counts": profile["counts"],
            "variables": profile["variables"],
            "warnings": profile["warnings"],
        },
        "plan": {
            "source": plan["source"],
            "items": [
                {
                    "id": item["id"],
                    "method": item["method"],
                    "method_label": item["method_label"],
                    "title": item["title"],
                    "variables": item["variables"],
                    "rationale": item["rationale"],
                }
                for item in plan["items"]
            ],
        },
        "results": _json_safe(results),
        "summary": {
            "title": report_title,
            "n_analyses": len(results),
            "n_tables": table_number,
            "significant_findings": _findings(results),
        },
        "report": {
            "title": report_title,
            "subtitle": report_options.get("subtitle") or "AI 智能数据分析 · 最小验证原型",
            "organization": report_options.get("organization") or "",
            "author": report_options.get("author") or "",
            "sections": [
                "一、数据概况",
                "二、分析方法",
                "三、分析结果",
                "四、结论与建议",
                "五、研究局限",
                "附录 A 变量字典",
                "附录 B 可复现信息",
            ],
        },
        "reproducibility": {
            "input_sha256": source.get("sha256"),
            "input_filename": source.get("filename"),
            "input_size_bytes": source.get("size_bytes"),
            "generated_at": generated_at,
            "tool_version": __version__,
            "schema_version": SCHEMA_VERSION,
            "python_version": platform.python_version(),
            "numpy_version": np.__version__,
            "pandas_version": pd.__version__,
            "random_seed": None,
            "deterministic": True,
        },
        "limitations": [],
    }
    document["limitations"] = STATIC_LIMITATIONS + _dynamic_limitations(document, profile)
    return _json_safe(document)


def summarize_for_console(document: dict[str, Any]) -> str:
    """命令行摘要输出（便于 demo 验收）。"""
    summary = document.get("summary") or {}
    lines = [
        f"输入：{document.get('meta', {}).get('input', {}).get('filename')}  "
        f"SHA-256={str(document.get('reproducibility', {}).get('input_sha256'))[:16]}…",
        f"样本：N={document.get('dataset', {}).get('n_rows')}，变量数={document.get('dataset', {}).get('n_columns')}，"
        f"表数={summary.get('n_tables')}，分析数={summary.get('n_analyses')}",
    ]
    for finding in summary.get("significant_findings", [])[:8]:
        lines.append("  - " + finding)
    return "\n".join(lines)
