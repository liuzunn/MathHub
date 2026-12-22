"""变量识别与数据概况：类型判定、角色、描述统计、样本适用性警告。"""
from __future__ import annotations

import math
from typing import Any, Sequence

import numpy as np
import pandas as pd

TYPE_LABELS = {
    "continuous": "连续",
    "nominal": "名义",
    "ordinal": "有序",
    "id": "ID",
    "text": "文本",
}
ROLE_LABELS = {
    "id": "标识",
    "group": "分组变量",
    "scale_item": "量表题",
    "numeric": "数值变量",
    "text": "文本",
}
VALID_TYPES = set(TYPE_LABELS)
VALID_ROLES = set(ROLE_LABELS)

_ORDINAL_NAME_HINTS = ("年级", "等级", "学历", "程度", "级别", "段位", "排序")
_ID_NAME_HINTS = ("编号", "学号", "序号", "工号", "id", "ID", "code", "Code")
_LIKELY_GROUP_MAX_LEVELS = 20


def _is_integer_like(series: pd.Series) -> bool:
    values = series.dropna()
    if values.empty:
        return False
    return bool(np.all(np.equal(np.mod(values.to_numpy(dtype=float), 1), 0)))


def _looks_like_id(series: pd.Series, name: str) -> bool:
    lowered = name.lower()
    if any(hint.lower() in lowered for hint in _ID_NAME_HINTS):
        return True
    values = series.dropna()
    if values.empty:
        return False
    # 形如 S0001 / 20240001 的唯一编码
    if pd.api.types.is_object_dtype(values) or pd.api.types.is_string_dtype(values):
        text = values.astype(str)
        if text.nunique() == len(values) and len(values) >= 20:
            lengths = text.str.len()
            if lengths.nunique() == 1 and text.str.match(r"^[A-Za-z]*\d+$").all():
                return True
    if pd.api.types.is_numeric_dtype(values) and values.nunique() == len(values) and len(values) >= 20:
        as_float = values.to_numpy(dtype=float)
        if np.all(np.equal(np.diff(np.sort(as_float)), 1.0)):
            return True
    return False


def infer_variable_type(
    series: pd.Series,
    name: str,
    declared: str | None = None,
    is_scale_item: bool = False,
) -> str:
    """推断变量类型：continuous / nominal / ordinal / id / text。"""
    if declared:
        if declared not in VALID_TYPES:
            raise ValueError(f"未知变量类型 {declared!r}（{name}），可选：{sorted(VALID_TYPES)}")
        return declared
    if _looks_like_id(series, name):
        return "id"
    if is_scale_item:
        return "ordinal"
    if pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
        values = series.dropna()
        unique = int(values.nunique())
        if unique <= 1:
            return "continuous"
        if unique == 2:
            return "nominal"
        if unique <= 10 and _is_integer_like(values):
            numeric = values.to_numpy(dtype=float)
            # 仅把取值区间紧凑的小整数（如 1–5 Likert、0–10 量表）视为有序变量；
            # 年龄 18–25 这类整数区间较宽，仍按连续变量处理。
            if float(numeric.min()) >= 0 and float(numeric.max()) <= 10:
                return "ordinal"
        return "continuous"
    # 文本/分类
    values = series.dropna()
    if values.empty:
        return "nominal"
    unique = int(values.nunique())
    text = values.astype(str)
    avg_len = float(text.str.len().mean())
    ratio = unique / max(len(values), 1)
    if avg_len >= 10 and ratio >= 0.25:
        return "text"
    if ratio >= 0.9 and avg_len >= 6:
        return "text"
    if unique <= 10 and (ratio < 0.6 or avg_len < 8):
        if any(hint in name for hint in _ORDINAL_NAME_HINTS):
            return "ordinal"
        return "nominal"
    if ratio > 0.6 and avg_len >= 8:
        return "text"
    return "nominal"


def numeric_stats(series: pd.Series) -> dict[str, Any]:
    """数值变量描述统计（与 SPSS 常用定义一致：sd 使用 n-1）。"""
    values = series.dropna().to_numpy(dtype=float)
    if values.size == 0:
        return {}
    return {
        "mean": round(float(np.mean(values)), 6),
        "sd": round(float(np.std(values, ddof=1)), 6) if values.size > 1 else None,
        "min": round(float(np.min(values)), 6),
        "q1": round(float(np.percentile(values, 25)), 6),
        "median": round(float(np.median(values)), 6),
        "q3": round(float(np.percentile(values, 75)), 6),
        "max": round(float(np.max(values)), 6),
        "skewness": round(float(pd.Series(values).skew()), 6) if values.size > 2 else None,
        "kurtosis": round(float(pd.Series(values).kurt()), 6) if values.size > 3 else None,
    }


def category_counts(series: pd.Series, limit: int = 20) -> list[dict[str, Any]]:
    counts = series.dropna().astype(str).value_counts()
    total = int(counts.sum())
    result = []
    for value, count in counts.head(limit).items():
        result.append({
            "value": str(value),
            "count": int(count),
            "percent": round(100.0 * count / total, 2) if total else 0.0,
        })
    return result


def _declared(options: dict[str, Any], key: str) -> dict[str, Any]:
    value = options.get(key) or {}
    if not isinstance(value, dict):
        raise ValueError(f"options.{key} 必须是对象（列名 -> 声明值）")
    return value


def _scale_items(options: dict[str, Any]) -> set[str]:
    items: set[str] = set()
    for scale in options.get("scales") or []:
        for item in scale.get("items", []):
            items.add(str(item))
    return items


def build_profile(frame: pd.DataFrame, options: dict[str, Any] | None = None) -> dict[str, Any]:
    """生成数据概况：每列类型/角色/缺失/唯一值/描述统计/频数 + 全局警告。"""
    options = options or {}
    declared_types = _declared(options, "variable_types")
    declared_roles = _declared(options, "roles")
    labels = _declared(options, "labels")
    scale_items = _scale_items(options)
    warnings: list[str] = []

    n_rows = int(frame.shape[0])
    n_columns = int(frame.shape[1])
    missing_cells = int(frame.isna().to_numpy().sum())
    total_cells = max(n_rows * n_columns, 1)
    variables: list[dict[str, Any]] = []
    valid_columns: list[str] = []

    for name in frame.columns:
        name = str(name)
        series = frame[name]
        declared_type = declared_types.get(name)
        declared_role = declared_roles.get(name)
        if declared_type and declared_type not in VALID_TYPES:
            raise ValueError(f"options.variable_types[{name!r}] 非法：{declared_type}")
        if declared_role and declared_role not in VALID_ROLES:
            raise ValueError(f"options.roles[{name!r}] 非法：{declared_role}")
        is_scale_item = name in scale_items
        var_type = infer_variable_type(series, name, declared=declared_type, is_scale_item=is_scale_item)
        if declared_role:
            role = declared_role
        elif var_type == "id":
            role = "id"
        elif var_type == "text":
            role = "text"
        elif is_scale_item:
            role = "scale_item"
        elif var_type in {"nominal", "ordinal"}:
            role = "group"
        else:
            role = "numeric"

        n_valid = int(series.notna().sum())
        n_missing = int(series.isna().sum())
        variable: dict[str, Any] = {
            "name": name,
            "label": str(labels.get(name) or name),
            "type": var_type,
            "type_label": TYPE_LABELS[var_type],
            "role": role,
            "role_label": ROLE_LABELS[role],
            "n_valid": n_valid,
            "n_missing": n_missing,
            "missing_rate": round(n_missing / max(n_rows, 1), 4),
            "unique": int(series.nunique(dropna=True)),
            "declared": bool(declared_type or declared_role or is_scale_item),
            "warnings": [],
        }
        if var_type in {"continuous", "ordinal"} and pd.api.types.is_numeric_dtype(series):
            variable["stats"] = numeric_stats(series)
        if var_type in {"nominal", "ordinal"} and variable["unique"] <= _LIKELY_GROUP_MAX_LEVELS:
            variable["levels"] = category_counts(series)
        var_warnings: list[str] = variable["warnings"]
        if n_missing > 0 and n_missing / max(n_rows, 1) > 0.2:
            var_warnings.append(f"缺失率 {n_missing / n_rows:.1%} 偏高，分析按可用样本处理。")
        if n_valid <= 1:
            var_warnings.append("有效值不足，已从分析候选中排除。")
        if var_type == "text" and role != "id":
            var_warnings.append("长文本列不参与统计分析，仅用于数据概况展示。")
        if var_type == "nominal" and variable["unique"] > _LIKELY_GROUP_MAX_LEVELS:
            var_warnings.append("类别数过多，不适合作为分组变量。")
        if n_valid > 0:
            valid_columns.append(name)
        variables.append(variable)

    if n_rows < 30:
        warnings.append(f"样本量 N={n_rows} 偏小，参数检验结果需谨慎解释。")
    if n_rows < 10:
        warnings.append("样本量过小（N<10），多数推断统计不适用。")
    numeric_vars = [v for v in variables if v["type"] == "continuous"]
    group_vars = [v for v in variables if v["role"] == "group"]
    scale_items_found = [v for v in variables if v["role"] == "scale_item"]
    if not numeric_vars:
        warnings.append("未识别到连续型变量，相关/回归/参数检验不可用。")
    if not group_vars:
        warnings.append("未识别到分组变量，差异检验不可用。")
    if scale_items_found and len(scale_items_found) < 2:
        warnings.append("量表题不足 2 个，无法计算信度与 KMO。")
    for variable in variables:
        if variable["n_valid"] < 5:
            warnings.append(f"变量 {variable['name']!r} 有效样本不足 5 个。")
    counts: dict[str, int] = {key: 0 for key in TYPE_LABELS}
    for variable in variables:
        counts[variable["type"]] += 1

    return {
        "n_rows": n_rows,
        "n_columns": n_columns,
        "n_complete_rows": int(frame.dropna().shape[0]),
        "missing_cells": missing_cells,
        "missing_rate": round(missing_cells / total_cells, 4),
        "variables": variables,
        "counts": counts,
        "type_labels": TYPE_LABELS,
        "role_labels": ROLE_LABELS,
        "warnings": warnings,
    }
