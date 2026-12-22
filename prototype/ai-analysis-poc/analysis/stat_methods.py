"""确定性统计方法实现。

每个方法接收 DataFrame、分析规格（spec）和上下文（context），
返回契约化结果字典：statistics（原始数值）、tables（三线表）、
conclusion（模板结论）、warnings（假设检查警告）。

统计口径尽量对齐 SPSS 常用默认设置：
* 独立样本 t 检验：先做 Levene 方差齐性检验，p<0.05 采用 Welch 校正；
* ANOVA：组间/组内平方和，效应量 eta 方；
* 卡方：Pearson 卡方，期望频数 <5 时警告；
* Mann-Whitney U / Kruskal-Wallis：带结（ties）校正的正态近似；
* 回归：最小二乘 OLS，t 检验与 F 检验基于 t/F 分布。
"""
from __future__ import annotations

import math
from itertools import combinations
from typing import Any, Iterable, Sequence

import numpy as np
import pandas as pd

from . import distributions as dist
from .formatting import fmt, format_p, p_cell, p_statement, percent, stars, table

METHOD_LABELS = {
    "descriptives": "描述统计与频数分析",
    "reliability": "Cronbach's alpha 信度分析",
    "kmo_bartlett": "KMO 与 Bartlett 球形检验",
    "normality": "Shapiro-Wilk 正态性检验",
    "independent_t_test": "独立样本 t 检验",
    "paired_t_test": "配对样本 t 检验",
    "one_way_anova": "单因素方差分析",
    "mann_whitney": "Mann-Whitney U 检验",
    "kruskal_wallis": "Kruskal-Wallis H 检验",
    "chi_square": "卡方独立性检验",
    "correlation": "相关分析",
    "ols_simple": "一元线性回归",
    "ols_multiple": "多元线性回归",
}

METHOD_DESCRIPTIONS = {
    "descriptives": "对连续变量报告 N、均值、标准差、最小值、中位数、最大值；对分类变量报告频数与百分比。",
    "reliability": "以 Cronbach's alpha 衡量量表内部一致性，alpha = k/(k-1) × [1 - Σs²_i / s²_total]，并给出校正项总相关与删除该项目后的 alpha。",
    "kmo_bartlett": "KMO 取样适切性量数由相关系数矩阵与偏相关矩阵计算；Bartlett 球形检验统计量为 -(N-1-(2p+5)/6)·ln|R|，服从 df=p(p-1)/2 的卡方分布。",
    "normality": "Shapiro-Wilk 检验用于判断数据是否偏离正态（n≤5000）。p<0.05 提示偏离正态，需谨慎使用参数检验或改用非参数方法。",
    "independent_t_test": "独立样本 t 检验比较两组均值差异；先做 Levene 方差齐性检验，方差不齐时采用 Welch 校正自由度。",
    "paired_t_test": "配对样本 t 检验比较同一批对象两次测量的均值差异，统计量为差值均值除以差值标准误。",
    "one_way_anova": "单因素方差分析检验 k 组均值是否相等，F = MS组间 / MS组内，效应量使用 eta 方。",
    "mann_whitney": "Mann-Whitney U 检验为非参数两组差异检验，基于合并秩次，正态近似并做结校正。",
    "kruskal_wallis": "Kruskal-Wallis H 检验为非参数多组差异检验，H 近似服从 df=k-1 的卡方分布，并做结校正。",
    "chi_square": "Pearson 卡方独立性检验比较两个分类变量的频数分布，效应量为 Cramér's V；期望频数<5 时结果需谨慎。",
    "correlation": "Pearson 相关衡量线性相关，Spearman 相关基于秩次衡量单调相关；p 值由 t 近似检验给出。",
    "ols_simple": "一元普通最小二乘回归，报告系数、标准误、t 检验、R² 与模型 F 检验。",
    "ols_multiple": "多元普通最小二乘回归，分类预测变量按哑变量处理（首水平为参照），报告偏回归系数、标准误、t、VIF、R²、调整 R² 与 F 检验。",
}

_SIGNIFICANCE_NOTE = "注：*** p<0.001，** p<0.01，* p<0.05；括号内为标准误（如适用）。"
_STANDARD_LEVEL_ORDERS = {
    "年级": ["大一", "大二", "大三", "大四", "研一", "研二", "研三", "博士"],
    "学历": ["高中", "大专", "本科", "硕士", "博士"],
    "性别": ["男", "女"],
    "是否使用AI": ["否", "是"],
}


# ---------------------------------------------------------------------------
# 通用辅助
# ---------------------------------------------------------------------------
def _clean(frame: pd.DataFrame, columns: Sequence[str]) -> pd.DataFrame:
    unique_columns = list(dict.fromkeys(str(c) for c in columns))
    missing = [c for c in unique_columns if c not in frame.columns]
    if missing:
        raise ValueError("数据中不存在变量：" + "、".join(missing))
    return frame[unique_columns].dropna()


def require_numeric(frame: pd.DataFrame, columns: Sequence[str]) -> None:
    """校验变量为数值型，否则给出可读错误。"""
    for column in columns:
        if column not in frame.columns:
            raise ValueError(f"数据中不存在变量：{column}")
        if not pd.api.types.is_numeric_dtype(frame[column]):
            raise ValueError(f"变量 {column!r} 不是数值型（当前为 {frame[column].dtype}），无法进行该检验")


def _as_float(series: pd.Series | Iterable[float]) -> np.ndarray:
    return np.asarray(series, dtype=float)


def _mean(values: np.ndarray) -> float:
    return float(np.mean(values))


def _sd(values: np.ndarray) -> float:
    return float(np.std(values, ddof=1)) if values.size > 1 else 0.0


def _median(values: np.ndarray) -> float:
    return float(np.median(values))


def _iqr_text(values: np.ndarray) -> str:
    q1, q3 = np.percentile(values, [25, 75])
    return f"{fmt(float(q1))}–{fmt(float(q3))}"


def ordered_levels(series: pd.Series, name: str, declared: Sequence[str] | None = None) -> list[str]:
    """确定分类水平顺序：显式声明 > 数值排序 > 标准顺序 > 频数降序。"""
    values = [str(v) for v in series.dropna().unique()]
    if declared:
        ordered = [str(v) for v in declared if str(v) in values]
        ordered += [v for v in values if v not in ordered]
        return ordered
    for key, order in _STANDARD_LEVEL_ORDERS.items():
        if key in name:
            ordered = [v for v in order if v in values]
            if len(ordered) == len(values):
                return ordered
            break
    if pd.api.types.is_numeric_dtype(series):
        return [str(v) for v in sorted(values, key=lambda item: float(item))]
    counts = series.dropna().astype(str).value_counts()
    return [str(v) for v in counts.index]


def _group_arrays(
    frame: pd.DataFrame,
    group_col: str,
    outcome_col: str,
    level_orders: dict[str, list[str]] | None,
) -> tuple[list[str], list[np.ndarray], pd.DataFrame]:
    require_numeric(frame, [outcome_col])
    sub = _clean(frame, [group_col, outcome_col])
    levels = ordered_levels(sub[group_col], group_col, (level_orders or {}).get(group_col))
    groups = [sub.loc[sub[group_col].astype(str) == level, outcome_col].to_numpy(dtype=float) for level in levels]
    return levels, groups, sub


def levene_test(groups: Sequence[np.ndarray]) -> dict[str, float] | None:
    """Levene 方差齐性检验（基于均值绝对离差，与 SPSS/scipy center='mean' 一致）。

    对 Z_ij = |Y_ij - mean(Y_i)| 做单因素方差分析，得到 W 统计量。
    """
    arrays = [np.asarray(g, dtype=float) for g in groups if np.asarray(g).size > 1]
    k = len(arrays)
    if k < 2:
        return None
    n_total = sum(a.size for a in arrays)
    if n_total <= k:
        return None
    deviations = [np.abs(a - _mean(a)) for a in arrays]
    means = [_mean(a) for a in deviations]
    grand = _mean(np.concatenate(deviations))
    numerator = sum(a.size * (m - grand) ** 2 for a, m in zip(deviations, means))
    denominator = sum(float(np.sum((a - m) ** 2)) for a, m in zip(deviations, means))
    if denominator == 0:
        return None
    statistic = ((n_total - k) / (k - 1)) * (numerator / denominator)
    df1, df2 = k - 1, n_total - k
    return {"statistic": statistic, "df1": float(df1), "df2": float(df2), "p": dist.f_sf(statistic, df1, df2)}


def shapiro_test(values: np.ndarray) -> dict[str, float] | None:
    """Shapiro-Wilk 检验；样本量不适用时返回 None。"""
    values = np.asarray(values, dtype=float)
    values = values[~np.isnan(values)]
    if values.size < 3 or values.size > 5000:
        return None
    if float(np.ptp(values)) == 0:
        return None
    try:
        w, p = dist.shapiro_wilk(values)
    except ValueError:
        return None
    return {"W": w, "p": p}


def _normality_warning(values: np.ndarray, label: str) -> str | None:
    result = shapiro_test(values)
    if result and result["p"] < 0.05:
        return f"{label}的 Shapiro-Wilk 检验 {p_statement(result['p'])}，提示偏离正态，参数检验结果需谨慎解释。"
    return None


def _effect_interpretation(value: float, thresholds: Sequence[float], texts: Sequence[str]) -> str:
    for threshold, text in zip(thresholds, texts):
        if abs(value) >= threshold:
            return text
    return texts[-1]


def _result(
    result_id: str,
    method: str,
    title: str,
    variables: Sequence[str],
    n: int,
    statistics: dict[str, Any],
    tables: list[dict[str, Any]],
    conclusion: str,
    warnings: Sequence[str] | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    return {
        "id": result_id,
        "method": method,
        "method_label": METHOD_LABELS.get(method, method),
        "title": title,
        "variables": list(variables),
        "n": int(n),
        "statistics": statistics,
        "tables": tables,
        "conclusion": conclusion,
        "assumption_note": note or "",
        "warnings": list(warnings or []),
    }


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


# ---------------------------------------------------------------------------
# 1. 描述统计与频数
# ---------------------------------------------------------------------------
def descriptives(frame: pd.DataFrame, spec: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    profile_map = context["profile_map"]
    numeric_names = spec.get("numeric") or [
        v["name"] for v in context["profile"]["variables"]
        if v["type"] == "continuous" and v["name"] in frame.columns
    ]
    categorical_names = spec.get("categorical") or [
        v["name"] for v in context["profile"]["variables"]
        if v["role"] == "group" and v["name"] in frame.columns and v["unique"] <= 10
    ]
    tables: list[dict[str, Any]] = []
    statistics: dict[str, Any] = {"numeric": {}, "categorical": {}}
    warnings: list[str] = []

    numeric_rows: list[list[str]] = []
    for name in numeric_names:
        if name not in frame.columns:
            raise ValueError(f"数据中不存在变量：{name}")
        values = frame[name].dropna().to_numpy(dtype=float)
        if values.size == 0:
            warnings.append(f"变量 {name!r} 无有效数据，已跳过。")
            continue
        variable = profile_map.get(name, {})
        stats = variable.get("stats") or {}
        numeric_rows.append([
            name, str(int(values.size)), fmt(stats.get("mean")), fmt(stats.get("sd")),
            fmt(stats.get("min")), fmt(stats.get("median")), fmt(stats.get("max")),
            fmt(stats.get("skewness")),
        ])
        statistics["numeric"][name] = {**stats, "n": int(values.size)}
    if numeric_rows:
        tables.append(table(
            0, "连续变量描述统计",
            ["变量", "N", "均值", "标准差", "最小值", "中位数", "最大值", "偏度"],
            numeric_rows,
            note="注：标准差使用 n-1 分母；偏度=0 表示大致对称。",
        ))

    categorical_rows: list[list[str]] = []
    for name in categorical_names:
        if name not in frame.columns:
            raise ValueError(f"数据中不存在变量：{name}")
        series = frame[name].dropna()
        if series.empty:
            continue
        levels = ordered_levels(series, name, (context.get("level_orders") or {}).get(name))
        counts = series.astype(str).value_counts()
        total = int(counts.sum())
        statistics["categorical"][name] = {
            "n": total,
            "levels": [{"value": level, "count": int(counts.get(level, 0))} for level in levels],
        }
        for level in levels:
            count = int(counts.get(level, 0))
            categorical_rows.append([name, level, str(count), _pct(count / total) if total else "0.0%"])
    if categorical_rows:
        tables.append(table(
            0, "分类变量频数分布",
            ["变量", "类别", "频数", "百分比"],
            categorical_rows,
            note="注：百分比基于该变量的有效样本计算；缺失值不纳入频数。",
        ))

    conclusion_parts = [f"有效样本共 {len(frame)} 行。"]
    if numeric_rows:
        conclusion_parts.append(f"连续变量 {len(numeric_rows)} 个，已报告集中趋势与离散程度。")
    if categorical_rows:
        conclusion_parts.append(f"分类变量按水平报告频数与百分比，便于检查样本结构与极端类别。")
    conclusion = "".join(conclusion_parts)
    return _result("", "descriptives", "描述统计与频数分析", list(numeric_names) + list(categorical_names),
                   len(frame), statistics, tables, conclusion, warnings)


# ---------------------------------------------------------------------------
# 2. Cronbach's alpha
# ---------------------------------------------------------------------------
def cronbach_alpha(matrix: np.ndarray) -> tuple[float, np.ndarray]:
    """返回 (alpha, 项目方差)；基于协方差矩阵计算。"""
    k = matrix.shape[1]
    if k < 2:
        raise ValueError("Cronbach's alpha 至少需要 2 个项目")
    item_vars = np.var(matrix, axis=0, ddof=1)
    total_var = np.var(matrix.sum(axis=1), ddof=1)
    if total_var == 0:
        raise ValueError("量表总分方差为 0，无法计算 alpha")
    alpha = k / (k - 1) * (1.0 - item_vars.sum() / total_var)
    return float(alpha), item_vars


def _alpha_interpretation(alpha: float) -> str:
    if alpha >= 0.9:
        return "优秀"
    if alpha >= 0.8:
        return "良好"
    if alpha >= 0.7:
        return "可接受"
    if alpha >= 0.6:
        return "勉强可接受"
    return "偏低"


def _alpha_for_items(frame: pd.DataFrame, items: Sequence[str]) -> dict[str, Any] | None:
    sub = _clean(frame, list(items))
    n = int(sub.shape[0])
    if n < 3 or len(items) < 2:
        return None
    matrix = sub.to_numpy(dtype=float)
    alpha, item_vars = cronbach_alpha(matrix)
    total = matrix.sum(axis=1)
    item_rows = []
    for index, item in enumerate(items):
        rest = np.delete(matrix, index, axis=1).sum(axis=1)
        corrected_r = _pearson_corr(matrix[:, index], rest)
        if len(items) > 2:
            alpha_deleted, _ = cronbach_alpha(np.delete(matrix, index, axis=1))
        else:
            alpha_deleted = float("nan")
        item_rows.append({
            "item": item,
            "mean": float(np.mean(matrix[:, index])),
            "sd": float(np.std(matrix[:, index], ddof=1)),
            "corrected_item_total": corrected_r,
            "alpha_if_deleted": alpha_deleted,
        })
    return {"n": n, "k": len(items), "alpha": alpha, "item_stats": item_rows}


def _pearson_corr(x: np.ndarray, y: np.ndarray) -> float:
    """Pearson 相关系数（协方差与标准差同时用 n-1 或同时用 n，比值一致）。"""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    if x.size < 3 or y.size != x.size:
        return float("nan")
    dx = x - x.mean()
    dy = y - y.mean()
    denominator = math.sqrt(float(dx @ dx) * float(dy @ dy))
    if denominator == 0:
        return float("nan")
    return float((dx @ dy) / denominator)


def reliability(frame: pd.DataFrame, spec: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    scales = spec.get("scales")
    if not scales:
        scales = context.get("scales") or []
    if not scales:
        raise ValueError("信度分析需要 options.scales 声明量表（名称 + 题项列表）")
    summary_rows: list[list[str]] = []
    statistics: dict[str, Any] = {"scales": {}}
    warnings: list[str] = []
    item_rows: list[list[str]] = []
    for scale in scales:
        name = str(scale.get("name") or "量表")
        items = [str(item) for item in scale.get("items", [])]
        info = _alpha_for_items(frame, items)
        if info is None:
            warnings.append(f"量表 {name!r} 有效样本不足或题项不足 2 个，已跳过。")
            continue
        level = _alpha_interpretation(info["alpha"])
        summary_rows.append([name, str(info["k"]), str(info["n"]), fmt(info["alpha"], 3), level])
        statistics["scales"][name] = {
            "k": info["k"], "n": info["n"], "alpha": info["alpha"],
            "interpretation": level,
            "item_stats": info["item_stats"],
        }
        for item in info["item_stats"]:
            item_rows.append([
                f"{name}-{item['item']}", fmt(item["mean"], 2), fmt(item["sd"], 2),
                fmt(item["corrected_item_total"], 3),
                fmt(item["alpha_if_deleted"], 3) if not math.isnan(item["alpha_if_deleted"]) else "—",
            ])
        if info["alpha"] < 0.6:
            warnings.append(f"量表 {name!r} 的 alpha={info['alpha']:.3f} 低于 0.6，内部一致性不足。")
        if info["n"] < 30:
            warnings.append(f"量表 {name!r} 有效样本 N={info['n']} 偏小，alpha 估计不稳定。")
    if not summary_rows:
        raise ValueError("没有任何量表可以计算信度，请检查 options.scales 与数据列名")
    tables = [table(
        0, "量表信度分析摘要",
        ["量表", "题项数", "N", "Cronbach's α", "评价"],
        summary_rows,
        note=_SIGNIFICANCE_NOTE + " α≥0.7 通常认为可接受；α 过高（>0.95）可能提示题目冗余。",
    )]
    if item_rows:
        tables.append(table(
            0, "项总计统计",
            ["项目", "均值", "标准差", "校正项总相关", "删除后 α"],
            item_rows,
            note="注：校正项总相关是该题与其余题项总分的相关；删除后 α 便于判断是否删题。",
        ))
    first_scale_name = next(iter(statistics["scales"]), str(scales[0].get("name") or "量表"))
    main = statistics["scales"].get(first_scale_name, {})
    best_alpha = max((s["alpha"] for s in statistics["scales"].values()), default=0.0)
    conclusion = (
        f"共检验 {len(statistics['scales'])} 个量表。主要量表 {first_scale_name} "
        f"的 Cronbach's α={fmt(main.get('alpha'), 3)}，信度{_alpha_interpretation(best_alpha)}；"
        "若删除某题后 α 明显上升，可考虑修订量表题项。"
    )
    variables = [item for scale in scales for item in scale.get("items", [])]
    return _result("", "reliability", "量表信度分析", variables, sum(s["n"] for s in statistics["scales"].values()) // max(len(statistics["scales"]), 1), statistics, tables, conclusion, warnings)


# ---------------------------------------------------------------------------
# 3. KMO 与 Bartlett
# ---------------------------------------------------------------------------
def _corr_matrix(matrix: np.ndarray) -> np.ndarray:
    return np.corrcoef(matrix, rowvar=False)


def kmo_bartlett(frame: pd.DataFrame, spec: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    scales = spec.get("scales") or context.get("scales") or []
    items = spec.get("items")
    if not items:
        if not scales:
            raise ValueError("KMO/Bartlett 需要题项列表（options.scales 或 analyses.items）")
        items = scales[0].get("items", [])
    items = [str(item) for item in items]
    sub = _clean(frame, items)
    n, p = int(sub.shape[0]), len(items)
    if p < 2:
        raise ValueError("KMO/Bartlett 至少需要 2 个题项")
    if n <= p + 2:
        raise ValueError("样本量不足以计算相关矩阵的逆")
    corr = _corr_matrix(sub.to_numpy(dtype=float))
    if not np.all(np.isfinite(corr)):
        raise ValueError("题项存在零方差，无法计算相关矩阵")
    det = float(np.linalg.det(corr))
    warnings: list[str] = []
    if det <= 0:
        raise ValueError("相关矩阵奇异（行列式≤0），无法计算 KMO/Bartlett")
    inv_corr = np.linalg.inv(corr)
    partial = np.zeros_like(corr)
    for i in range(p):
        for j in range(p):
            if i != j:
                partial[i, j] = -inv_corr[i, j] / math.sqrt(inv_corr[i, i] * inv_corr[j, j])
    triu = np.triu_indices(p, k=1)
    r2_sum = float(np.sum(corr[triu] ** 2))
    p2_sum = float(np.sum(partial[triu] ** 2))
    if r2_sum + p2_sum == 0:
        raise ValueError("相关矩阵与偏相关矩阵均无信息，无法计算 KMO")
    kmo = r2_sum / (r2_sum + p2_sum)
    # 单项 MSA
    msa_values = []
    for i in range(p):
        mask = [j for j in range(p) if j != i]
        r2_i = float(np.sum(corr[i, mask] ** 2))
        p2_i = float(np.sum(partial[i, mask] ** 2))
        msa_values.append({"item": items[i], "msa": r2_i / (r2_i + p2_i) if (r2_i + p2_i) else float("nan")})
    chi2 = -(n - 1 - (2 * p + 5) / 6.0) * math.log(det)
    df = p * (p - 1) / 2
    p_value = dist.chi2_sf(chi2, df)
    if kmo >= 0.9:
        kmo_text = "极佳"
    elif kmo >= 0.8:
        kmo_text = "良好"
    elif kmo >= 0.7:
        kmo_text = "中等"
    elif kmo >= 0.6:
        kmo_text = "勉强可接受"
    else:
        kmo_text = "不适合"
    if p_value >= 0.05:
        warnings.append("Bartlett 球形检验不显著，相关矩阵接近单位矩阵，不适合做因子分析。")
    if kmo < 0.6:
        warnings.append(f"KMO={kmo:.3f} 低于 0.6，题项间共同变异不足。")
    low_msa = [row for row in msa_values if row["msa"] < 0.5]
    if low_msa:
        warnings.append("以下题项的单项 MSA<0.5：" + "、".join(row["item"] for row in low_msa))
    statistics = {
        "n": n, "n_items": p, "kmo": kmo, "kmo_interpretation": kmo_text,
        "bartlett_chi2": float(chi2), "bartlett_df": float(df), "bartlett_p": p_value,
        "determinant": det, "msa": msa_values,
    }
    tables = [
        table(
            0, "KMO 与 Bartlett 球形检验",
            ["指标", "数值", "说明"],
            [
                ["KMO 取样适切性量数", fmt(kmo, 3), f"KMO 评价：{kmo_text}（≥0.7 较好）"],
                ["Bartlett 近似卡方", fmt(chi2, 3), f"df={df:.0f}"],
                ["Bartlett 显著性", p_cell(p_value), "p<0.05 表示相关矩阵适合因子分析"],
                ["样本量 N / 题项数", f"{n} / {p}", "KMO 建议 N 至少为题项数的 5–10 倍"],
            ],
            note="注：KMO = Σr²/(Σr²+Σp²)，其中 r 为相关系数、p 为偏相关系数；Bartlett 检验相关矩阵是否为单位矩阵。",
        ),
        table(
            0, "题项取样适切性（MSA）",
            ["题项", "MSA"],
            [[row["item"], fmt(row["msa"], 3)] for row in msa_values],
            note="注：单项 MSA<0.5 通常建议从量表中剔除该题项。",
        ),
    ]
    conclusion = (
        f"KMO={fmt(kmo, 3)}（{kmo_text}），Bartlett 球形检验 χ²({df:.0f})={fmt(chi2, 3)}，"
        f"{p_statement(p_value)}，"
        + ("说明题项间存在足够共同变异，适合进行探索性因子分析。" if p_value < 0.05 else "未达到球形检验显著标准，需谨慎解读。")
    )
    return _result("", "kmo_bartlett", "KMO 与 Bartlett 球形检验", items, n, statistics, tables, conclusion, warnings)


# ---------------------------------------------------------------------------
# 4. Shapiro-Wilk 正态性
# ---------------------------------------------------------------------------
def normality(frame: pd.DataFrame, spec: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    variables = spec.get("variables") or [
        v["name"] for v in context["profile"]["variables"] if v["type"] == "continuous" and v["name"] in frame.columns
    ]
    rows: list[list[str]] = []
    statistics: dict[str, Any] = {"variables": {}}
    warnings: list[str] = []
    for name in variables:
        values = frame[name].dropna().to_numpy(dtype=float)
        result = shapiro_test(values)
        if result is None:
            warnings.append(f"变量 {name!r} 的样本量或分布不适用于 Shapiro-Wilk，已跳过。")
            continue
        normal = result["p"] >= 0.05
        statistics["variables"][name] = {"n": int(values.size), "W": result["W"], "p": result["p"], "normal": normal}
        rows.append([name, str(int(values.size)), fmt(result["W"], 4), p_cell(result["p"]), "未拒绝正态" if normal else "偏离正态"])
        if not normal:
            warnings.append(f"变量 {name!r} 显著偏离正态（{p_statement(result['p'])}）。")
    if not rows:
        raise ValueError("没有可用于正态性检验的变量")
    tables = [table(
        0, "Shapiro-Wilk 正态性检验",
        ["变量", "N", "W", "p", "结论"],
        rows,
        note=_SIGNIFICANCE_NOTE + " p≥0.05 表示未拒绝正态性假设；大样本下轻微偏离也会显著。",
    )]
    normal_count = sum(1 for item in statistics["variables"].values() if item["normal"])
    total = len(statistics["variables"])
    conclusion = (
        f"共检验 {total} 个连续变量，其中 {normal_count} 个未显著偏离正态。"
        "对显著偏离正态的变量，建议优先使用非参数检验（如 Mann-Whitney U、Kruskal-Wallis H）。"
    )
    return _result("", "normality", "正态性检验", variables, max(item["n"] for item in statistics["variables"].values()), statistics, tables, conclusion, warnings)


# ---------------------------------------------------------------------------
# 5. 独立样本 t 检验
# ---------------------------------------------------------------------------
def independent_t_test(frame: pd.DataFrame, spec: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    group_col = spec.get("group")
    outcome = spec.get("outcome")
    if not group_col or not outcome:
        raise ValueError("独立样本 t 检验需要指定 group 与 outcome")
    levels, groups, sub = _group_arrays(frame, str(group_col), str(outcome), context.get("level_orders"))
    if len(groups) != 2:
        raise ValueError(f"独立样本 t 检验要求分组变量恰有 2 个水平，当前为 {len(levels)} 个：{levels}")
    if min(g.size for g in groups) < 2:
        raise ValueError("独立样本 t 检验要求每组至少 2 个观测")
    x1, x2 = groups[0], groups[1]
    n1, n2 = int(x1.size), int(x2.size)
    m1, m2 = _mean(x1), _mean(x2)
    s1, s2 = _sd(x1), _sd(x2)
    levene = levene_test(groups)
    pooled_var = ((n1 - 1) * s1 ** 2 + (n2 - 1) * s2 ** 2) / (n1 + n2 - 2)
    pooled_sd = math.sqrt(pooled_var) if pooled_var > 0 else 0.0
    if pooled_sd == 0:
        raise ValueError("两组内部方差均为 0，无法进行 t 检验")
    mean_diff = m1 - m2
    se_student = math.sqrt(pooled_var * (1 / n1 + 1 / n2))
    t_student = mean_diff / se_student if se_student else float("nan")
    df_student = n1 + n2 - 2
    p_student = dist.t_sf_two_sided(t_student, df_student)
    se_welch = math.sqrt(s1 ** 2 / n1 + s2 ** 2 / n2)
    t_welch = mean_diff / se_welch if se_welch else float("nan")
    df_welch = (s1 ** 2 / n1 + s2 ** 2 / n2) ** 2 / (
        (s1 ** 2 / n1) ** 2 / (n1 - 1) + (s2 ** 2 / n2) ** 2 / (n2 - 1)
    ) if n1 > 1 and n2 > 1 else float(n1 + n2 - 2)
    p_welch = dist.t_sf_two_sided(t_welch, df_welch)
    use_welch = bool(levene is None or levene["p"] < 0.05)
    t_value = t_welch if use_welch else t_student
    df_value = df_welch if use_welch else df_student
    p_value = p_welch if use_welch else p_student
    se_value = se_welch if use_welch else se_student
    ci_low = mean_diff - dist.t_ppf(0.975, df_value) * se_value
    ci_high = mean_diff + dist.t_ppf(0.975, df_value) * se_value
    cohen_d = mean_diff / pooled_sd
    hedges_g = cohen_d * (1 - 3 / (4 * (n1 + n2) - 9))
    warnings: list[str] = []
    if levene is not None and levene["p"] < 0.05:
        warnings.append("Levene 检验提示方差不齐（p<0.05），已采用 Welch 校正 t 检验。")
    if min(n1, n2) < 30:
        warnings.append("至少一组样本量小于 30，t 检验结果需谨慎解释。")
    for label, values in zip(levels, groups):
        if float(np.std(values, ddof=1)) == 0:
            warnings.append(f"组 {label} 的方差为 0。")
    if lev := _normality_warning(x1, f"组 {levels[0]} 的{outcome}"):
        warnings.append(lev)
    if lev := _normality_warning(x2, f"组 {levels[1]} 的{outcome}"):
        warnings.append(lev)
    statistics = {
        "group_variable": group_col, "outcome": outcome,
        "groups": [
            {"level": levels[0], "n": n1, "mean": m1, "sd": s1, "median": _median(x1)},
            {"level": levels[1], "n": n2, "mean": m2, "sd": s2, "median": _median(x2)},
        ],
        "mean_difference": mean_diff, "ci95": [ci_low, ci_high],
        "levene": levene,
        "student_t": t_student, "student_df": df_student, "student_p": p_student,
        "welch_t": t_welch, "welch_df": df_welch, "welch_p": p_welch,
        "used": "welch" if use_welch else "student",
        "chosen_t": t_value, "chosen_df": df_value, "chosen_p": p_value,
        "cohen_d": cohen_d, "hedges_g": hedges_g,
    }
    group_rows = [
        [levels[0], str(n1), fmt(m1, 3), fmt(s1, 3), fmt(_median(x1), 3)],
        [levels[1], str(n2), fmt(m2, 3), fmt(s2, 3), fmt(_median(x2), 3)],
    ]
    test_rows = []
    if levene is not None:
        test_rows.append([
            "Levene 方差齐性", fmt(levene["statistic"], 3), f"{levene['df1']:.0f}, {levene['df2']:.0f}",
            p_cell(levene["p"]), "p≥0.05 视为方差齐",
        ])
    test_rows.append([
        "t（方差齐性假设）", fmt(t_student, 3), f"{df_student}", p_cell(p_student),
        "不采用" if use_welch else "采用",
    ])
    test_rows.append([
        "t（Welch 校正）", fmt(t_welch, 3), fmt(df_welch, 2), p_cell(p_welch),
        "采用" if use_welch else "备选",
    ])
    tables = [
        table(0, f"不同{group_col}在{outcome}上的描述统计",
              ["组别", "N", "均值", "标准差", "中位数"], group_rows,
              note="注：标准差使用 n-1 分母。"),
        table(0, f"独立样本 t 检验结果（{outcome} ~ {group_col}）",
              ["检验项", "统计量", "df", "p", "说明"], test_rows,
              note=_SIGNIFICANCE_NOTE + f" 均值差 = {fmt(mean_diff, 3)}，95%CI [{fmt(ci_low, 3)}, {fmt(ci_high, 3)}]，Cohen's d={fmt(cohen_d, 3)}。"),
    ]
    significant = p_value < 0.05
    direction = levels[0] if mean_diff > 0 else levels[1]
    if significant:
        conclusion = (
            f"独立样本 t 检验显示，{levels[0]}组与{levels[1]}组在{outcome}上差异显著 "
            f"（t({fmt(df_value, 2)})={fmt(t_value, 3)}，{p_statement(p_value)}，"
            f"{'Welch 校正' if use_welch else '方差齐性假设'}）；"
            f"{direction}组均值更高（均值差 {fmt(abs(mean_diff), 3)}）。效应量 Cohen's d={fmt(abs(cohen_d), 3)}，"
            f"属于{_effect_interpretation(abs(cohen_d), [0.8, 0.5, 0.2], ['大', '中', '小', '很小'])}效应。"
        )
    else:
        conclusion = (
            f"独立样本 t 检验未发现{levels[0]}组与{levels[1]}组在{outcome}上的显著差异 "
            f"（t({fmt(df_value, 2)})={fmt(t_value, 3)}，{p_statement(p_value)}）。"
        )
    return _result("", "independent_t_test", f"{group_col}对{outcome}的独立样本 t 检验", [str(group_col), str(outcome)],
                   int(sub.shape[0]), statistics, tables, conclusion, warnings)


# ---------------------------------------------------------------------------
# 6. 配对样本 t 检验
# ---------------------------------------------------------------------------
def paired_t_test(frame: pd.DataFrame, spec: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    var1 = spec.get("var1")
    var2 = spec.get("var2")
    if not var1 or not var2:
        raise ValueError("配对样本 t 检验需要指定 var1 与 var2")
    require_numeric(frame, [str(var1), str(var2)])
    sub = _clean(frame, [str(var1), str(var2)])
    if sub.shape[0] < 2:
        raise ValueError("配对样本不足 2 对")
    a = sub[str(var1)].to_numpy(dtype=float)
    b = sub[str(var2)].to_numpy(dtype=float)
    diff = b - a
    n = int(diff.size)
    mean_diff = _mean(diff)
    sd_diff = _sd(diff)
    if sd_diff == 0:
        raise ValueError("两次测量差值标准差为 0，无法进行配对 t 检验")
    se = sd_diff / math.sqrt(n)
    t_value = mean_diff / se
    df = n - 1
    p_value = dist.t_sf_two_sided(t_value, df)
    ci_low = mean_diff - dist.t_ppf(0.975, df) * se
    ci_high = mean_diff + dist.t_ppf(0.975, df) * se
    dz = mean_diff / sd_diff
    warnings: list[str] = []
    if n < 30:
        warnings.append("配对样本量小于 30，检验功效有限。")
    if level_warning := _normality_warning(diff, f"{var2}与{var1}的差值"):
        warnings.append(level_warning)
    statistics = {
        "var1": var1, "var2": var2, "n_pairs": n,
        "var1_mean": _mean(a), "var1_sd": _sd(a),
        "var2_mean": _mean(b), "var2_sd": _sd(b),
        "mean_difference": mean_diff, "sd_difference": sd_diff, "se_difference": se,
        "t": t_value, "df": df, "p": p_value, "ci95": [ci_low, ci_high], "cohen_dz": dz,
    }
    group_rows = [
        [str(var1), str(n), fmt(_mean(a), 3), fmt(_sd(a), 3), fmt(_median(a), 3)],
        [str(var2), str(n), fmt(_mean(b), 3), fmt(_sd(b), 3), fmt(_median(b), 3)],
        ["差值（" + str(var2) + "−" + str(var1) + "）", str(n), fmt(mean_diff, 3), fmt(sd_diff, 3), fmt(_median(diff), 3)],
    ]
    test_rows = [[
        "配对 t", fmt(t_value, 3), f"{df}", p_cell(p_value),
        f"95%CI [{fmt(ci_low, 3)}, {fmt(ci_high, 3)}]，Cohen's dz={fmt(dz, 3)}",
    ]]
    tables = [
        table(0, f"{var2}与{var1}的描述统计与差值",
              ["测量", "N", "均值", "标准差", "中位数"], group_rows,
              note="注：差值为第二次测量减第一次测量；标准差使用 n-1 分母。"),
        table(0, f"配对样本 t 检验（{var1} → {var2}）",
              ["检验项", "统计量", "df", "p", "说明"], test_rows,
              note=_SIGNIFICANCE_NOTE + " Cohen's dz 使用差值标准差标准化。"),
    ]
    significant = p_value < 0.05
    if significant:
        trend = "上升" if mean_diff > 0 else "下降"
        conclusion = (
            f"配对样本 t 检验显示，{var2}相对{var1}的变化显著 "
            f"（t({df})={fmt(t_value, 3)}，{p_statement(p_value)}）；"
            f"均值差为 {fmt(mean_diff, 3)}（95%CI [{fmt(ci_low, 3)}, {fmt(ci_high, 3)}]），即平均{trend} "
            f"{fmt(abs(mean_diff), 3)} 分，效应量 dz={fmt(dz, 3)}。"
        )
    else:
        conclusion = (
            f"配对样本 t 检验未发现{var2}与{var1}的显著差异（t({df})={fmt(t_value, 3)}，{p_statement(p_value)}）。"
        )
    return _result("", "paired_t_test", f"{var1}与{var2}的配对样本 t 检验", [str(var1), str(var2)], n, statistics, tables, conclusion, warnings)


# ---------------------------------------------------------------------------
# 7. 单因素 ANOVA
# ---------------------------------------------------------------------------
def one_way_anova(frame: pd.DataFrame, spec: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    factor = spec.get("factor")
    outcome = spec.get("outcome")
    if not factor or not outcome:
        raise ValueError("单因素 ANOVA 需要指定 factor 与 outcome")
    levels, groups, sub = _group_arrays(frame, str(factor), str(outcome), context.get("level_orders"))
    min_size = min(g.size for g in groups)
    if len(groups) < 2 or min_size < 2:
        raise ValueError("ANOVA 需要至少 2 组且每组至少 2 个观测")
    n_total = int(sub.shape[0])
    k = len(groups)
    means = [_mean(g) for g in groups]
    grand = _mean(sub[str(outcome)].to_numpy(dtype=float))
    ss_between = sum(g.size * (m - grand) ** 2 for g, m in zip(groups, means))
    ss_within = sum(float(np.sum((g - m) ** 2)) for g, m in zip(groups, means))
    ss_total = ss_between + ss_within
    df_between, df_within = k - 1, n_total - k
    ms_between = ss_between / df_between
    ms_within = ss_within / df_within if df_within > 0 else float("nan")
    if ms_within == 0 or math.isnan(ms_within):
        raise ValueError("组内方差为 0，无法计算 F 统计量")
    f_value = ms_between / ms_within
    p_value = dist.f_sf(f_value, df_between, df_within)
    eta2 = ss_between / ss_total if ss_total else float("nan")
    omega2 = (ss_between - df_between * ms_within) / (ss_total + ms_within) if ss_total else float("nan")
    levene = levene_test(groups)
    warnings: list[str] = []
    if levene and levene["p"] < 0.05:
        warnings.append("Levene 检验提示方差不齐（p<0.05），ANOVA 的方差齐性假设可能不成立，可改用 Welch ANOVA 或 Kruskal-Wallis H。")
    if min_size < 30:
        warnings.append("至少一组样本量小于 30，ANOVA 结果需谨慎解释。")
    for label, values in zip(levels, groups):
        if warning := _normality_warning(values, f"组 {label} 的{outcome}"):
            warnings.append(warning)
    statistics = {
        "factor": factor, "outcome": outcome,
        "groups": [{"level": level, "n": int(g.size), "mean": m, "sd": _sd(g), "median": _median(g)}
                   for level, g, m in zip(levels, groups, means)],
        "ss_between": float(ss_between), "ss_within": float(ss_within), "ss_total": float(ss_total),
        "df_between": df_between, "df_within": df_within,
        "ms_between": float(ms_between), "ms_within": float(ms_within),
        "F": float(f_value), "p": float(p_value), "eta_squared": float(eta2), "omega_squared": float(omega2),
        "levene": levene,
    }
    group_rows = [[level, str(int(g.size)), fmt(m, 3), fmt(_sd(g), 3), fmt(_median(g), 3)]
                  for level, g, m in zip(levels, groups, means)]
    group_rows.append(["合计", str(n_total), fmt(grand, 3), fmt(_sd(sub[str(outcome)].to_numpy(dtype=float)), 3),
                       fmt(_median(sub[str(outcome)].to_numpy(dtype=float)), 3)])
    anova_rows = [
        ["组间", fmt(ss_between, 3), str(df_between), fmt(ms_between, 3), fmt(f_value, 3), p_cell(p_value)],
        ["组内", fmt(ss_within, 3), str(df_within), fmt(ms_within, 3), "—", "—"],
        ["总计", fmt(ss_total, 3), str(df_between + df_within), "—", "—", "—"],
    ]
    tables = [
        table(0, f"不同{factor}在{outcome}上的描述统计",
              ["组别", "N", "均值", "标准差", "中位数"], group_rows,
              note="注：标准差使用 n-1 分母。"),
        table(0, f"单因素方差分析结果（{outcome} ~ {factor}）",
              ["变异来源", "平方和 SS", "df", "均方 MS", "F", "p"], anova_rows,
              note=_SIGNIFICANCE_NOTE + f" η²={fmt(eta2, 3)}（组间平方和占总平方和比例）。"),
    ]
    significant = p_value < 0.05
    if significant:
        high = levels[int(np.argmax(means))]
        low = levels[int(np.argmin(means))]
        conclusion = (
            f"单因素方差分析显示，不同{factor}的{outcome}存在显著差异 "
            f"（F({df_between}, {df_within})={fmt(f_value, 3)}，{p_statement(p_value)}，η²={fmt(eta2, 3)}）；"
            f"其中{high}组均值最高（{fmt(max(means), 3)}），{low}组最低（{fmt(min(means), 3)}）。"
            "POC 版本未进行事后多重比较（如 Tukey），组间两两差异需另行检验。"
        )
    else:
        conclusion = (
            f"单因素方差分析未发现不同{factor}的{outcome}存在显著差异 "
            f"（F({df_between}, {df_within})={fmt(f_value, 3)}，{p_statement(p_value)}）。"
        )
    return _result("", "one_way_anova", f"{factor}对{outcome}的单因素方差分析", [str(factor), str(outcome)],
                   n_total, statistics, tables, conclusion, warnings)


# ---------------------------------------------------------------------------
# 8. Mann-Whitney U
# ---------------------------------------------------------------------------
def _rank_values(values: np.ndarray) -> np.ndarray:
    return pd.Series(values).rank(method="average").to_numpy(dtype=float)


def mann_whitney(frame: pd.DataFrame, spec: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    group_col = spec.get("group")
    outcome = spec.get("outcome")
    if not group_col or not outcome:
        raise ValueError("Mann-Whitney U 需要指定 group 与 outcome")
    levels, groups, sub = _group_arrays(frame, str(group_col), str(outcome), context.get("level_orders"))
    if len(groups) != 2:
        raise ValueError("Mann-Whitney U 要求分组变量恰有 2 个水平")
    x1, x2 = groups[0], groups[1]
    n1, n2 = int(x1.size), int(x2.size)
    combined = np.concatenate([x1, x2])
    n = n1 + n2
    ranks = _rank_values(combined)
    r1 = float(ranks[:n1].sum())
    u1 = r1 - n1 * (n1 + 1) / 2
    u2 = n1 * n2 - u1
    u_value = min(u1, u2)
    tie_counts = pd.Series(combined).value_counts()
    tie_sum = float(sum(t ** 3 - t for t in tie_counts if t > 1))
    sigma = math.sqrt(n1 * n2 / 12 * ((n + 1) - tie_sum / (n * (n - 1))) if n > 1 else 0.0)
    if sigma == 0:
        raise ValueError("秩次方差为 0，无法计算 Mann-Whitney U 检验")
    z_value = max(0.0, (abs(u1 - n1 * n2 / 2) - 0.5) / sigma)
    p_value = 2 * dist.norm_sf(abs(z_value))
    effect_r = abs(z_value) / math.sqrt(n)
    warnings: list[str] = []
    if min(n1, n2) < 10:
        warnings.append("至少一组样本量小于 10，正态近似 p 值可能不准确。")
    statistics = {
        "group_variable": group_col, "outcome": outcome,
        "groups": [{"level": levels[0], "n": n1, "median": _median(x1), "iqr": _iqr_text(x1)},
                   {"level": levels[1], "n": n2, "median": _median(x2), "iqr": _iqr_text(x2)}],
        "U1": float(u1), "U2": float(u2), "U": float(u_value), "z": float(z_value),
        "p": float(p_value), "effect_r": float(effect_r), "tie_correction_sum": tie_sum,
    }
    rows = [[levels[0], str(n1), fmt(_median(x1), 3), _iqr_text(x1)],
            [levels[1], str(n2), fmt(_median(x2), 3), _iqr_text(x2)]]
    test_rows = [["Mann-Whitney U", fmt(u_value, 1), fmt(z_value, 3), p_cell(p_value),
                  f"效应量 r={fmt(effect_r, 3)}；结校正项={fmt(tie_sum, 1)}"]]
    tables = [
        table(0, f"不同{group_col}在{outcome}上的中位数与四分位距",
              ["组别", "N", "中位数", "四分位距 IQR"], rows,
              note="注：四分位距为 P25–P75。"),
        table(0, f"Mann-Whitney U 检验结果（{outcome} ~ {group_col}）",
              ["检验项", "U", "Z", "p", "说明"], test_rows,
              note=_SIGNIFICANCE_NOTE + " Z 已做结校正与连续性校正，p 为双侧。"),
    ]
    significant = p_value < 0.05
    if significant:
        higher = levels[0] if _median(x1) > _median(x2) else levels[1]
        conclusion = (
            f"Mann-Whitney U 检验显示，{levels[0]}组与{levels[1]}组在{outcome}上的分布差异显著 "
            f"（U={fmt(u_value, 1)}，Z={fmt(z_value, 3)}，{p_statement(p_value)}）；"
            f"{higher}组的中位数更高，效应量 r={fmt(effect_r, 3)}。"
        )
    else:
        conclusion = (
            f"Mann-Whitney U 检验未发现{levels[0]}组与{levels[1]}组在{outcome}上的显著差异 "
            f"（U={fmt(u_value, 1)}，Z={fmt(z_value, 3)}，{p_statement(p_value)}）。"
        )
    return _result("", "mann_whitney", f"{group_col}对{outcome}的 Mann-Whitney U 检验",
                   [str(group_col), str(outcome)], n, statistics, tables, conclusion, warnings)


# ---------------------------------------------------------------------------
# 9. Kruskal-Wallis
# ---------------------------------------------------------------------------
def kruskal_wallis(frame: pd.DataFrame, spec: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    factor = spec.get("factor")
    outcome = spec.get("outcome")
    if not factor or not outcome:
        raise ValueError("Kruskal-Wallis 需要指定 factor 与 outcome")
    levels, groups, sub = _group_arrays(frame, str(factor), str(outcome), context.get("level_orders"))
    if len(groups) < 2:
        raise ValueError("Kruskal-Wallis 需要至少 2 组")
    n = int(sum(g.size for g in groups))
    combined = np.concatenate(groups)
    ranks = _rank_values(combined)
    start = 0
    rank_means: list[float] = []
    for group in groups:
        rank_means.append(float(ranks[start:start + group.size].mean()) if group.size else float("nan"))
        start += group.size
    h_value = 12 / (n * (n + 1)) * sum(g.size * rm ** 2 for g, rm in zip(groups, rank_means)) - 3 * (n + 1)
    tie_counts = pd.Series(combined).value_counts()
    tie_sum = float(sum(t ** 3 - t for t in tie_counts if t > 1))
    correction = 1 - tie_sum / (n ** 3 - n) if n > 1 else 1.0
    h_corrected = h_value / correction if correction > 0 else h_value
    df = len(groups) - 1
    p_value = dist.chi2_sf(h_corrected, df)
    effect = h_corrected / (n - 1) if n > 1 else float("nan")
    warnings: list[str] = []
    if min(g.size for g in groups) < 5:
        warnings.append("至少一组样本量小于 5，卡方近似 p 值可能不准确。")
    statistics = {
        "factor": factor, "outcome": outcome,
        "groups": [{"level": level, "n": int(g.size), "median": _median(g),
                    "mean_rank": rm, "iqr": _iqr_text(g)}
                   for level, g, rm in zip(levels, groups, rank_means)],
        "H": float(h_value), "H_corrected": float(h_corrected), "tie_correction": float(correction),
        "df": df, "p": float(p_value), "epsilon_squared": float(effect),
    }
    rows = [[level, str(int(g.size)), fmt(_median(g), 3), fmt(rm, 2), _iqr_text(g)]
            for level, g, rm in zip(levels, groups, rank_means)]
    test_rows = [["Kruskal-Wallis H", fmt(h_corrected, 3), str(df), p_cell(p_value),
                  f"ε²={fmt(effect, 3)}；结校正因子={fmt(correction, 4)}"]]
    tables = [
        table(0, f"不同{factor}在{outcome}上的中位数与平均秩",
              ["组别", "N", "中位数", "平均秩", "四分位距 IQR"], rows,
              note="注：平均秩为各组在合并秩次中的平均名次。"),
        table(0, f"Kruskal-Wallis H 检验结果（{outcome} ~ {factor}）",
              ["检验项", "统计量", "df", "p", "说明"], test_rows,
              note=_SIGNIFICANCE_NOTE + " H 已做结校正，近似服从 df=k-1 的卡方分布。"),
    ]
    significant = p_value < 0.05
    if significant:
        high = levels[int(np.nanargmax(rank_means))]
        conclusion = (
            f"Kruskal-Wallis H 检验显示，不同{factor}的{outcome}分布存在显著差异 "
            f"（H({df})={fmt(h_corrected, 3)}，{p_statement(p_value)}，ε²={fmt(effect, 3)}）；"
            f"{high}组的平均秩最高。该结果不依赖正态性假设。"
        )
    else:
        conclusion = (
            f"Kruskal-Wallis H 检验未发现不同{factor}的{outcome}存在显著差异 "
            f"（H({df})={fmt(h_corrected, 3)}，{p_statement(p_value)}）。"
        )
    return _result("", "kruskal_wallis", f"{factor}对{outcome}的 Kruskal-Wallis H 检验",
                   [str(factor), str(outcome)], n, statistics, tables, conclusion, warnings)


# ---------------------------------------------------------------------------
# 10. 卡方独立性
# ---------------------------------------------------------------------------
def chi_square(frame: pd.DataFrame, spec: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    row_var = spec.get("row")
    col_var = spec.get("column") or spec.get("col")
    if not row_var or not col_var:
        raise ValueError("卡方检验需要指定 row 与 column")
    sub = _clean(frame, [str(row_var), str(col_var)])
    row_levels = ordered_levels(sub[str(row_var)], str(row_var), (context.get("level_orders") or {}).get(str(row_var)))
    col_levels = ordered_levels(sub[str(col_var)], str(col_var), (context.get("level_orders") or {}).get(str(col_var)))
    if len(row_levels) < 2 or len(col_levels) < 2:
        raise ValueError("卡方独立性检验要求两个变量均至少 2 个水平")
    observed = np.zeros((len(row_levels), len(col_levels)), dtype=float)
    for i, row_level in enumerate(row_levels):
        for j, col_level in enumerate(col_levels):
            observed[i, j] = float(np.sum((sub[str(row_var)].astype(str) == row_level)
                                          & (sub[str(col_var)].astype(str) == col_level)))
    total = float(observed.sum())
    row_totals = observed.sum(axis=1)
    col_totals = observed.sum(axis=0)
    expected = np.outer(row_totals, col_totals) / total
    if np.any(expected <= 0):
        raise ValueError("存在期望频数为 0 的单元格，卡方检验不适用")
    chi2 = float(np.sum((observed - expected) ** 2 / expected))
    df = (observed.shape[0] - 1) * (observed.shape[1] - 1)
    p_value = dist.chi2_sf(chi2, df)
    min_expected = float(expected.min())
    cells_below_5 = int(np.sum(expected < 5))
    cells_below_1 = int(np.sum(expected < 1))
    total_cells = int(expected.size)
    cramers_v = math.sqrt(chi2 / (total * min(observed.shape[0] - 1, observed.shape[1] - 1)))
    warnings: list[str] = []
    if cells_below_1:
        warnings.append(f"有 {cells_below_1} 个单元格期望频数小于 1，卡方近似可能严重失真。")
    elif cells_below_5:
        warnings.append(f"有 {cells_below_5}/{total_cells} 个单元格期望频数小于 5（{_pct(cells_below_5 / total_cells)}），卡方近似需谨慎。")
    if total < 40:
        warnings.append("总样本量小于 40，卡方检验功效不足。")
    statistics = {
        "row_variable": row_var, "column_variable": col_var, "n": int(total),
        "observed": observed.tolist(), "expected": expected.tolist(),
        "row_levels": row_levels, "column_levels": col_levels,
        "chi2": chi2, "df": df, "p": p_value, "cramers_v": cramers_v,
        "min_expected": min_expected, "cells_expected_below_5": cells_below_5,
        "cells_expected_below_1": cells_below_1,
    }
    crosstab_rows = []
    for i, row_level in enumerate(row_levels):
        cells = [f"{int(observed[i, j])} ({expected[i, j]:.1f})" for j in range(len(col_levels))]
        crosstab_rows.append([row_level, *cells, str(int(row_totals[i]))])
    crosstab_rows.append(["合计", *[str(int(v)) for v in col_totals], str(int(total))])
    test_rows = [
        ["Pearson 卡方", fmt(chi2, 3), str(df), p_cell(p_value), f"Cramér's V={fmt(cramers_v, 3)}"],
        ["最小期望频数", fmt(min_expected, 2), "—", "—", f"期望频数<5 的单元格 {cells_below_5}/{total_cells}"],
    ]
    tables = [
        table(0, f"{row_var} × {col_var} 交叉表（频数，括号内为期望频数）",
              [row_var] + [f"{col_var}={level}" for level in col_levels] + ["合计"],
              crosstab_rows,
              note="注：括号内为期望频数；期望频数<5 的单元格比例较高时卡方检验结果需谨慎。"),
        table(0, f"卡方独立性检验（{row_var} × {col_var}）",
              ["检验项", "统计量", "df", "p", "说明"], test_rows,
              note=_SIGNIFICANCE_NOTE + " Cramér's V 取值 0–1，越大表示关联越强。"),
    ]
    significant = p_value < 0.05
    if significant:
        conclusion = (
            f"卡方独立性检验显示，{row_var}与{col_var}存在显著关联 "
            f"（χ²({df})={fmt(chi2, 3)}，{p_statement(p_value)}，Cramér's V={fmt(cramers_v, 3)}）。"
            "交叉表中频数相对集中的单元格是解释关联方向的重点。"
        )
    else:
        conclusion = (
            f"卡方独立性检验未发现{row_var}与{col_var}的显著关联 "
            f"（χ²({df})={fmt(chi2, 3)}，{p_statement(p_value)}）。"
        )
    return _result("", "chi_square", f"{row_var}与{col_var}的卡方独立性检验",
                   [str(row_var), str(col_var)], int(total), statistics, tables, conclusion, warnings)


# ---------------------------------------------------------------------------
# 11. 相关分析
# ---------------------------------------------------------------------------
def _pearson_p(r: float, n: int) -> float:
    if n < 3:
        return float("nan")
    if abs(r) >= 1.0:
        return 0.0
    t_value = r * math.sqrt((n - 2) / (1 - r * r))
    return dist.t_sf_two_sided(t_value, n - 2)


def _fisher_ci(r: float, n: int) -> tuple[float, float]:
    if n < 4 or abs(r) >= 1.0:
        return float("nan"), float("nan")
    z = math.atanh(r)
    se = 1 / math.sqrt(n - 3)
    zcrit = dist.norm_ppf(0.975)
    return math.tanh(z - zcrit * se), math.tanh(z + zcrit * se)


def correlation(frame: pd.DataFrame, spec: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    pairs = spec.get("pairs")
    if not pairs:
        variables = spec.get("variables") or []
        pairs = [list(pair) for pair in combinations([str(v) for v in variables], 2)]
    if not pairs:
        raise ValueError("相关分析需要指定 pairs 或至少 2 个 variables")
    methods = [str(m).lower() for m in spec.get("methods", ["pearson", "spearman"])]
    rows: list[list[str]] = []
    statistics: dict[str, Any] = {"pairs": []}
    warnings: list[str] = []
    for pair in pairs:
        if len(pair) != 2:
            raise ValueError("相关分析的每个 pair 必须包含 2 个变量")
        x_name, y_name = str(pair[0]), str(pair[1])
        sub = _clean(frame, [x_name, y_name])
        n = int(sub.shape[0])
        if n < 4:
            warnings.append(f"{x_name} 与 {y_name} 的有效样本不足 4 对，已跳过。")
            continue
        x = sub[x_name].to_numpy(dtype=float)
        y = sub[y_name].to_numpy(dtype=float)
        r = _pearson_corr(x, y)
        p_r = _pearson_p(r, n)
        rho = _pearson_corr(_rank_values(x), _rank_values(y))
        p_rho = _pearson_p(rho, n) if not math.isnan(rho) else float("nan")
        ci_low, ci_high = _fisher_ci(r, n)
        if n < 30:
            warnings.append(f"{x_name} 与 {y_name} 的有效样本 N={n}<30，相关系数估计不稳定。")
        item: dict[str, Any] = {"x": x_name, "y": y_name, "n": n, "pearson_r": r, "pearson_p": p_r,
                                 "pearson_ci95": [ci_low, ci_high], "spearman_rho": rho, "spearman_p": p_rho}
        statistics["pairs"].append(item)
        row = [f"{x_name} – {y_name}", str(n)]
        if "pearson" in methods:
            row += [fmt(r, 3), p_cell(p_r)]
        if "spearman" in methods:
            row += [fmt(rho, 3), p_cell(p_rho)]
        rows.append(row)
    if not rows:
        raise ValueError("没有可计算的相关对")
    header = ["变量对", "N"]
    if "pearson" in methods:
        header += ["Pearson r", "p"]
    if "spearman" in methods:
        header += ["Spearman ρ", "p"]
    tables = [table(0, "相关分析结果", header, rows,
                    note=_SIGNIFICANCE_NOTE + " Pearson 相关衡量线性关系，Spearman 相关基于秩次，对单调非线性关系更稳健。")]
    significant_pairs = [item for item in statistics["pairs"] if item["pearson_p"] < 0.05]
    conclusion = (
        f"共检验 {len(statistics['pairs'])} 对变量，其中 {len(significant_pairs)} 对达到 p<0.05 的显著相关。"
    )
    if significant_pairs:
        strongest = max(significant_pairs, key=lambda item: abs(item["pearson_r"]))
        conclusion += (
            f"最强相关为{strongest['x']}与{strongest['y']}（r={fmt(strongest['pearson_r'], 3)}，"
            f"{p_statement(strongest['pearson_p'])}），"
            f"方向为{'正' if strongest['pearson_r'] > 0 else '负'}相关。"
        )
    conclusion += "相关不等于因果，横断面数据无法排除混淆变量。"
    all_vars = sorted({name for pair in pairs for name in pair})
    return _result("", "correlation", "相关分析", [str(v) for v in all_vars],
                   max(item["n"] for item in statistics["pairs"]), statistics, tables, conclusion, warnings)


# ---------------------------------------------------------------------------
# 12. 线性回归
# ---------------------------------------------------------------------------
def _build_design(
    sub: pd.DataFrame,
    predictors: Sequence[str],
    profile_map: dict[str, dict[str, Any]],
) -> tuple[np.ndarray, list[str], list[dict[str, Any]], list[dict[str, Any]]]:
    columns = [np.ones(len(sub))]
    names = ["(常量)"]
    meta: list[dict[str, Any]] = []
    dummy_groups: list[dict[str, Any]] = []
    for name in predictors:
        series = sub[name]
        variable = profile_map.get(name, {})
        if (variable.get("type") in {"nominal", "ordinal"}
                or not pd.api.types.is_numeric_dtype(series)):
            dummies = pd.get_dummies(series.astype(str), drop_first=True, dtype=float)
            base_levels = sorted(series.astype(str).unique())
            dropped = base_levels[0]
            for column in dummies.columns:
                columns.append(dummies[column].to_numpy(dtype=float))
                term = f"{name}={column}"
                names.append(term)
                meta.append({"name": name, "term": term, "kind": "dummy",
                             "reference": dropped, "level": str(column)})
            dummy_groups.append({"variable": name, "reference": dropped})
        else:
            columns.append(series.to_numpy(dtype=float))
            names.append(name)
            meta.append({"name": name, "term": name, "kind": "numeric"})
    return np.column_stack(columns), names, meta, dummy_groups


def _ols(
    y: np.ndarray,
    design: np.ndarray,
    names: Sequence[str],
) -> dict[str, Any]:
    n, p_total = design.shape
    if n <= p_total:
        raise ValueError("样本量不足以估计回归模型（需 N > 预测变量数+1）")
    beta, *_ = np.linalg.lstsq(design, y, rcond=None)
    fitted = design @ beta
    residuals = y - fitted
    sse = float(residuals @ residuals)
    sst = float(np.sum((y - y.mean()) ** 2))
    df_resid = n - p_total
    df_model = p_total - 1
    mse = sse / df_resid
    if mse <= 0:
        raise ValueError("残差方差为 0，无法计算标准误")
    xtx_inv = np.linalg.inv(design.T @ design)
    se = np.sqrt(np.diag(xtx_inv) * mse)
    t_values = beta / se
    p_values = np.array([dist.t_sf_two_sided(float(t), df_resid) for t in t_values])
    r2 = 1 - sse / sst if sst > 0 else float("nan")
    adj_r2 = 1 - (1 - r2) * (n - 1) / df_resid if not math.isnan(r2) else float("nan")
    f_value = ((sst - sse) / df_model) / mse if df_model > 0 else float("nan")
    f_p = dist.f_sf(f_value, df_model, df_resid) if df_model > 0 else float("nan")
    se_estimate = math.sqrt(mse)
    ci = []
    crit = dist.t_ppf(0.975, df_resid)
    for b, s in zip(beta, se):
        ci.append((float(b - crit * s), float(b + crit * s)))
    # VIF（仅对非截距项）
    vif = []
    for j in range(1, p_total):
        others = np.column_stack([design[:, k] for k in range(p_total) if k != j])
        try:
            coef, *_ = np.linalg.lstsq(others, design[:, j], rcond=None)
            res = design[:, j] - others @ coef
            ss_res = float(res @ res)
            ss_tot = float(np.sum((design[:, j] - design[:, j].mean()) ** 2))
            r2_j = 1 - ss_res / ss_tot if ss_tot > 0 else 1.0
            vif.append(float("inf") if r2_j >= 1 else 1.0 / (1.0 - r2_j))
        except np.linalg.LinAlgError:
            vif.append(float("inf"))
    return {
        "beta": beta.tolist(), "se": se.tolist(), "t": t_values.tolist(), "p": p_values.tolist(),
        "names": list(names), "ci95": [[float(a), float(b)] for a, b in ci],
        "r2": float(r2), "adj_r2": float(adj_r2), "f": float(f_value), "f_p": float(f_p),
        "df_model": int(df_model), "df_resid": int(df_resid), "sse": sse, "sst": sst,
        "se_estimate": float(se_estimate), "n": n, "vif": vif,
        "residuals": residuals.tolist(), "fitted": fitted.tolist(),
    }


def _regression_common(spec: dict[str, Any], frame: pd.DataFrame, context: dict[str, Any], multiple: bool) -> dict[str, Any]:
    dependent = spec.get("dependent") or spec.get("outcome")
    predictors = [str(p) for p in (spec.get("predictors") or [])]
    if not dependent:
        raise ValueError("回归分析需要指定 dependent")
    if not predictors:
        raise ValueError("回归分析需要指定 predictors")
    if str(dependent) in predictors:
        raise ValueError("因变量不能同时作为预测变量")
    profile_map = context.get("profile_map") or {}
    require_numeric(frame, [str(dependent)])
    columns = [str(dependent)] + predictors
    sub = _clean(frame, columns)
    y = sub[str(dependent)].to_numpy(dtype=float)
    design, names, meta, dummy_groups = _build_design(sub, predictors, profile_map)
    ols = _ols(y, design, names)
    n = ols["n"]
    k_predictors = len(predictors)
    warnings: list[str] = []
    if n < 30:
        warnings.append("样本量小于 30，回归系数估计不稳定。")
    if n / max(k_predictors, 1) < 10:
        warnings.append(f"每个预测变量仅约 {n / max(k_predictors, 1):.1f} 个样本（<10），存在过拟合风险。")
    high_vif = [term for term, value in zip(names[1:], ols["vif"]) if math.isfinite(value) and value > 10]
    if high_vif:
        warnings.append("存在 VIF>10 的预测变量：" + "、".join(high_vif) + "，提示多重共线性。")
    try:
        normality = shapiro_test(np.asarray(ols["residuals"]))
        if normality and normality["p"] < 0.05:
            warnings.append(f"残差 Shapiro-Wilk 检验 {p_statement(normality['p'])}，提示残差可能偏离正态，系数显著性需谨慎解读。")
    except ValueError:
        normality = None
    std_beta = []
    for index, name in enumerate(names):
        if index == 0:
            std_beta.append(float("nan"))
            continue
        x_sd = float(np.std(design[:, index], ddof=1))
        y_sd = float(np.std(y, ddof=1))
        std_beta.append(float(ols["beta"][index] * x_sd / y_sd) if y_sd > 0 else float("nan"))
    model_rows = [
        ["N", str(n), "—", "—", "—", "—"],
        ["R²", fmt(ols["r2"], 3), "调整 R²", fmt(ols["adj_r2"], 3), "估计标准误", fmt(ols["se_estimate"], 3)],
        ["F", fmt(ols["f"], 3), "df", f"{ols['df_model']}, {ols['df_resid']}", "p", p_cell(ols["f_p"])],
    ]
    coef_rows = []
    for index, name in enumerate(names):
        if index == 0:
            continue
        ci_low, ci_high = ols["ci95"][index]
        coef_rows.append([
            name, fmt(ols["beta"][index], 3), fmt(ols["se"][index], 3),
            fmt(ols["t"][index], 3), p_cell(ols["p"][index]),
            f"[{fmt(ci_low, 2)}, {fmt(ci_high, 2)}]",
            fmt(ols["vif"][index - 1], 2) if index - 1 < len(ols["vif"]) else "—",
        ])
    tables = [
        table(0, "回归模型摘要", ["指标", "数值", "指标", "数值", "指标", "数值"], model_rows,
              note="注：调整 R² 考虑了预测变量个数；F 检验用于判断模型整体是否显著。"),
        table(0, "回归系数估计", ["变量", "B", "标准误", "t", "p", "95%CI", "VIF"], coef_rows,
              note=_SIGNIFICANCE_NOTE + " 分类预测变量以首个水平为参照的哑变量进入模型；VIF>10 提示共线性。"),
    ]
    significant_terms = [
        {"term": name, "b": float(ols["beta"][index]), "p": float(ols["p"][index])}
        for index, name in enumerate(names)
        if index > 0 and ols["p"][index] < 0.05
    ]
    if significant_terms:
        descriptions = "；".join(f"{item['term']}（B={fmt(item['b'], 3)}）" for item in significant_terms[:4])
        conclusion = (
            f"回归模型整体显著（F({ols['df_model']}, {ols['df_resid']})={fmt(ols['f'], 3)}，"
            f"{p_statement(ols['f_p'])}），R²={fmt(ols['r2'], 3)}，调整 R²={fmt(ols['adj_r2'], 3)}，"
            f"可解释{dependent}变异的约{fmt(ols['r2'] * 100, 1)}%。显著预测变量：{descriptions}。"
        )
    else:
        conclusion = (
            f"回归模型整体{'显著' if ols['f_p'] < 0.05 else '不显著'}"
            f"（F({ols['df_model']}, {ols['df_resid']})={fmt(ols['f'], 3)}，{p_statement(ols['f_p'])}），"
            f"R²={fmt(ols['r2'], 3)}，无单个预测变量达到 p<0.05。"
        )
    statistics = {
        "dependent": str(dependent), "predictors": predictors,
        "coefficients": [
            {"term": name, "B": float(ols["beta"][i]), "se": float(ols["se"][i]),
             "t": float(ols["t"][i]), "p": float(ols["p"][i]),
             "ci95": [float(ols["ci95"][i][0]), float(ols["ci95"][i][1])],
             "standardized_beta": std_beta[i],
             "vif": float(ols["vif"][i - 1]) if 0 < i <= len(ols["vif"]) else None,
             "kind": meta[i - 1]["kind"] if i - 1 < len(meta) else "numeric"}
            for i, name in enumerate(names)
        ],
        "r2": ols["r2"], "adj_r2": ols["adj_r2"], "f": ols["f"], "f_p": ols["f_p"],
        "df_model": ols["df_model"], "df_resid": ols["df_resid"],
        "se_estimate": ols["se_estimate"], "n": n,
        "residual_normality": normality,
        "dummy_groups": dummy_groups,
    }
    method = "ols_multiple" if multiple else "ols_simple"
    title = f"{dependent}的多元线性回归" if multiple else f"{dependent}的一元线性回归"
    return _result("", method, title, [str(dependent)] + predictors, n, statistics, tables, conclusion, warnings)


def ols_regression(frame: pd.DataFrame, spec: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    predictors = spec.get("predictors") or []
    return _regression_common(spec, frame, context, multiple=len(predictors) > 1)


# 方法注册表：planner 与引擎共用
METHOD_FUNCTIONS = {
    "descriptives": descriptives,
    "reliability": reliability,
    "kmo_bartlett": kmo_bartlett,
    "normality": normality,
    "independent_t_test": independent_t_test,
    "paired_t_test": paired_t_test,
    "one_way_anova": one_way_anova,
    "mann_whitney": mann_whitney,
    "kruskal_wallis": kruskal_wallis,
    "chi_square": chi_square,
    "correlation": correlation,
    "ols_simple": ols_regression,
    "ols_multiple": ols_regression,
}
