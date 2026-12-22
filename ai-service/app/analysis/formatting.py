"""报告/JSON 共用的数值格式化、显著性星号与三线表辅助函数。"""
from __future__ import annotations

import math
from typing import Any


def stars(p: float | None) -> str:
    """显著性星号：*** p<0.001, ** p<0.01, * p<0.05。"""
    if p is None or (isinstance(p, float) and math.isnan(p)):
        return ""
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return ""


def format_p(p: float | None, digits: int = 3) -> str:
    """p 值格式：小于 0.001 用 <0.001，其余保留 digits 位。"""
    if p is None or (isinstance(p, float) and math.isnan(p)):
        return "—"
    if p < 0.001:
        return "<0.001"
    return f"{p:.{digits}f}"


def p_cell(p: float | None, digits: int = 3) -> str:
    """表格中的 p 值单元格：数值 + 星号。"""
    return format_p(p, digits) + stars(p)


def p_statement(p: float | None, digits: int = 3) -> str:
    """正文里的 p 值表达：p<0.001*** 或 p=0.032*。"""
    if p is None or (isinstance(p, float) and math.isnan(p)):
        return "p=—"
    text = format_p(p, digits)
    suffix = stars(p)
    if text.startswith("<"):
        return f"p{text}{suffix}"
    return f"p={text}{suffix}"


def fmt(value: Any, digits: int = 3) -> str:
    """通用数值格式化：None/NaN -> —，整数不带小数点。"""
    if value is None:
        return "—"
    if isinstance(value, float) and math.isnan(value):
        return "—"
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, (int,)):
        return str(value)
    if isinstance(value, float):
        if abs(value) >= 1e6 or (0 < abs(value) < 1e-3):
            return f"{value:.2e}"
        return f"{value:.{digits}f}".rstrip("0").rstrip(".") if digits > 0 else f"{value:.0f}"
    return str(value)


def fmt_signed(value: float | None, digits: int = 3) -> str:
    """带符号的统计量格式（t/F/chi2 等）。"""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "—"
    text = f"{value:.{digits}f}"
    return text


def percent(value: float | None, digits: int = 1) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "—"
    return f"{value * 100:.{digits}f}%"


def table(
    number: int,
    caption: str,
    columns: list[str],
    rows: list[list[str]],
    note: str = "",
    column_widths: list[float] | None = None,
) -> dict[str, Any]:
    """构造契约化的三线表描述（JSON 与 Word 共用）。"""
    width = len(columns)
    for row in rows:
        if len(row) != width:
            raise ValueError(f"表格 {number} 行列数不一致：期望 {width}，实际 {len(row)}")
    payload: dict[str, Any] = {
        "number": number,
        "caption": caption,
        "columns": list(columns),
        "rows": [[str(cell) for cell in row] for row in rows],
        "note": note,
    }
    if column_widths:
        payload["column_widths"] = column_widths
    return payload
