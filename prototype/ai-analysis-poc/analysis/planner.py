"""分析计划生成：把数据概况 + 用户选项转换为可执行的确定性分析清单。

流程：profile（数据概况）→ plan（分析计划）→ compute（统计引擎）→ report（Word 报告）
"""
from __future__ import annotations

from typing import Any

from .stat_methods import METHOD_DESCRIPTIONS, METHOD_LABELS

METHOD_ALIASES = {
    "anova": "one_way_anova",
    "ttest": "independent_t_test",
    "t_test": "independent_t_test",
    "independent_t": "independent_t_test",
    "paired": "paired_t_test",
    "paired_t": "paired_t_test",
    "kmo": "kmo_bartlett",
    "alpha": "reliability",
    "cronbach": "reliability",
    "chi2": "chi_square",
    "chi_square_test": "chi_square",
    "mw": "mann_whitney",
    "mannwhitney": "mann_whitney",
    "kw": "kruskal_wallis",
    "kruskal": "kruskal_wallis",
    "corr": "correlation",
    "regression": "ols_multiple",
    "ols": "ols_multiple",
    "frequencies": "descriptives",
    "descriptive": "descriptives",
}

REQUIRED_SPECS = {
    "independent_t_test": ("group", "outcome"),
    "paired_t_test": ("var1", "var2"),
    "one_way_anova": ("factor", "outcome"),
    "mann_whitney": ("group", "outcome"),
    "kruskal_wallis": ("factor", "outcome"),
    "chi_square": ("row", "column"),
    "ols_simple": ("dependent", "predictors"),
    "ols_multiple": ("dependent", "predictors"),
}


def _normalize_method(spec: dict[str, Any]) -> str:
    method = str(spec.get("method") or "").strip()
    if not method:
        raise ValueError("每个分析必须包含 method 字段")
    method = METHOD_ALIASES.get(method, method)
    if method == "ols_multiple" and len(spec.get("predictors") or []) == 1:
        return "ols_simple"
    if method == "ols_simple" and len(spec.get("predictors") or []) > 1:
        return "ols_multiple"
    if method not in METHOD_LABELS:
        raise ValueError(f"未知分析方法 {method!r}，可用方法：{', '.join(sorted(METHOD_LABELS))}")
    return method


def _variables_of(method: str, spec: dict[str, Any]) -> list[str]:
    if method == "descriptives":
        return list(spec.get("numeric") or []) + list(spec.get("categorical") or [])
    if method == "reliability":
        return [str(item) for scale in spec.get("scales") or [] for item in scale.get("items", [])]
    if method == "kmo_bartlett":
        return [str(item) for item in spec.get("items") or []]
    if method == "normality":
        return [str(item) for item in spec.get("variables") or []]
    if method in {"independent_t_test", "mann_whitney"}:
        return [str(spec.get("group")), str(spec.get("outcome"))]
    if method in {"one_way_anova", "kruskal_wallis"}:
        return [str(spec.get("factor")), str(spec.get("outcome"))]
    if method == "paired_t_test":
        return [str(spec.get("var1")), str(spec.get("var2"))]
    if method == "chi_square":
        return [str(spec.get("row")), str(spec.get("column") or spec.get("col"))]
    if method == "correlation":
        pairs = spec.get("pairs") or []
        variables = [str(v) for v in spec.get("variables") or []]
        for pair in pairs:
            variables.extend(str(v) for v in pair)
        return sorted(set(variables))
    if method in {"ols_simple", "ols_multiple"}:
        return [str(spec.get("dependent"))] + [str(v) for v in spec.get("predictors") or []]
    return []


def _default_title(method: str, spec: dict[str, Any]) -> str:
    if method == "reliability":
        names = "、".join(str(scale.get("name")) for scale in spec.get("scales") or [] if scale.get("name"))
        return f"{names}量表信度分析" if names else METHOD_LABELS[method]
    if method == "kmo_bartlett":
        return "量表题项的 KMO 与 Bartlett 球形检验"
    if method in {"independent_t_test", "mann_whitney"}:
        return f"{spec.get('group')}对{spec.get('outcome')}的{METHOD_LABELS[method]}"
    if method in {"one_way_anova", "kruskal_wallis"}:
        return f"{spec.get('factor')}对{spec.get('outcome')}的{METHOD_LABELS[method]}"
    if method == "paired_t_test":
        return f"{spec.get('var1')}与{spec.get('var2')}的配对比较"
    if method == "chi_square":
        return f"{spec.get('row')}与{spec.get('column') or spec.get('col')}的{METHOD_LABELS[method]}"
    if method == "correlation":
        return "变量间相关分析"
    if method in {"ols_simple", "ols_multiple"}:
        return f"{spec.get('dependent')}的{'多元' if method == 'ols_multiple' else '一元'}线性回归"
    return METHOD_LABELS[method]


def _make_item(index: int, method: str, spec: dict[str, Any]) -> dict[str, Any]:
    spec = dict(spec)
    spec["method"] = method
    for key in REQUIRED_SPECS.get(method, ()):  # 缺失字段提前给出可读错误
        if not spec.get(key):
            raise ValueError(f"第 {index + 1} 个分析（{method}）缺少必填参数 {key!r}")
    if method in {"reliability", "kmo_bartlett"} and not (spec.get("scales") or spec.get("items")):
        spec["defer_scales"] = True
    variables = _variables_of(method, spec)
    return {
        "id": f"A{index + 1}",
        "method": method,
        "method_label": METHOD_LABELS[method],
        "title": str(spec.pop("title", "") or _default_title(method, spec)),
        "variables": variables,
        "spec": spec,
        "rationale": str(spec.get("rationale") or METHOD_DESCRIPTIONS.get(method, "")),
        "method_description": METHOD_DESCRIPTIONS.get(method, ""),
    }


def explicit_plan(options: dict[str, Any]) -> list[dict[str, Any]]:
    analyses = options.get("analyses") or []
    if not isinstance(analyses, list):
        raise ValueError("options.analyses 必须是数组")
    items: list[dict[str, Any]] = []
    for index, raw in enumerate(analyses):
        spec = {"method": raw} if isinstance(raw, str) else dict(raw or {})
        method = _normalize_method(spec)
        if method in {"reliability", "kmo_bartlett"} and not (spec.get("scales") or spec.get("items")):
            spec["scales"] = options.get("scales") or []
        items.append(_make_item(index, method, spec))
    if not items:
        raise ValueError("options.analyses 为空")
    return items


def _first(profile: dict[str, Any], predicate) -> dict[str, Any] | None:
    for variable in profile["variables"]:
        if predicate(variable):
            return variable
    return None


def auto_plan(profile: dict[str, Any], options: dict[str, Any]) -> list[dict[str, Any]]:
    """基于数据概况的保守自动计划：只选择满足基本条件的分析。"""
    continuous = [v["name"] for v in profile["variables"] if v["type"] == "continuous" and v["n_valid"] >= 8]
    group_vars = [v for v in profile["variables"] if v["role"] == "group" and 2 <= v["unique"] <= 10
                  and v["n_valid"] >= 10]
    binary_groups = [v["name"] for v in group_vars if v["unique"] == 2]
    multi_groups = [v["name"] for v in group_vars if 3 <= v["unique"] <= 8]
    existing_names = {variable["name"] for variable in profile["variables"]}
    items = [
        scale for scale in (options.get("scales") or [])
        if scale.get("items") and all(str(item) in existing_names for item in scale.get("items", []))
    ]
    analyses: list[dict[str, Any]] = []

    if continuous or group_vars:
        analyses.append({
            "method": "descriptives",
            "numeric": continuous[:8],
            "categorical": [v["name"] for v in group_vars[:8]],
        })
    if items:
        analyses.append({"method": "reliability", "scales": items})
        analyses.append({"method": "kmo_bartlett", "scales": items})
    if continuous:
        analyses.append({"method": "normality", "variables": continuous[:5]})
    if continuous and binary_groups:
        analyses.append({"method": "independent_t_test", "group": binary_groups[0], "outcome": continuous[0]})
    if continuous and multi_groups:
        analyses.append({"method": "one_way_anova", "factor": multi_groups[0], "outcome": continuous[0]})
    if len(group_vars) >= 2:
        analyses.append({"method": "chi_square", "row": group_vars[0]["name"], "column": group_vars[1]["name"]})
    if len(continuous) >= 2:
        analyses.append({"method": "correlation", "variables": continuous[:5], "methods": ["pearson", "spearman"]})
        if len(continuous) >= 3 and profile["n_rows"] >= 30:
            analyses.append({
                "method": "ols_multiple",
                "dependent": continuous[0],
                "predictors": continuous[1:4],
            })
    result: list[dict[str, Any]] = []
    for index, spec in enumerate(analyses):
        try:
            result.append(_make_item(index, spec["method"], spec))
        except ValueError:
            continue
    return result


def build_plan(profile: dict[str, Any], options: dict[str, Any]) -> dict[str, Any]:
    """返回 {source, items}；显式计划优先，否则使用自动计划。"""
    if options.get("analyses"):
        items = explicit_plan(options)
        return {"source": "explicit", "items": items}
    items = auto_plan(profile, options)
    if not items:
        raise ValueError("数据中没有可用于自动分析的结构，请通过 options.analyses 显式指定分析")
    return {"source": "auto", "items": items}
