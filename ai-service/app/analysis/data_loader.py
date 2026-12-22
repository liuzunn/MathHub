"""数据读取：CSV / XLSX（多 sheet 选择）、缺失值清洗、输入哈希。

设计目标
--------
* 只依赖 pandas + openpyxl，不依赖 scipy；
* 读取后统一为 DataFrame，数值列尽量转为数值型；
* 返回输入文件 SHA-256、大小、编码、工作表等可复现信息；
* 所有清洗动作都记录 warning，不做静默的数据丢弃。
"""
from __future__ import annotations

import csv
import hashlib
import io
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

import numpy as np
import pandas as pd

MAX_BYTES = 50 * 1024 * 1024
CSV_ENCODINGS = ("utf-8-sig", "utf-8", "gb18030", "gbk")
NUMBER_COERCE_RATIO = 0.98


class DataLoadError(ValueError):
    """数据文件无法读取或结构不符合要求。"""


@dataclass
class LoadedData:
    """一次读取的完整结果（数据 + 可复现元信息 + 警告）。"""

    frame: pd.DataFrame
    source: dict[str, Any]
    warnings: list[str] = field(default_factory=list)

    @property
    def n_rows(self) -> int:
        return int(self.frame.shape[0])

    @property
    def n_columns(self) -> int:
        return int(self.frame.shape[1])


def default_missing_tokens() -> list[str]:
    """默认缺失值标记；可在 options.missing_values 中覆盖/追加。"""
    return ["", "NA", "N/A", "NaN", "nan", "null", "NULL", "None", "-", "--", "—", "缺失", "未填"]


def _decode_csv(raw: bytes) -> tuple[str, str, list[str]]:
    warnings: list[str] = []
    for encoding in CSV_ENCODINGS:
        try:
            text = raw.decode(encoding)
            if encoding != CSV_ENCODINGS[0]:
                warnings.append(f"CSV 使用 {encoding} 编码解析（默认按 UTF-8 尝试失败后回退）。")
            return text, encoding, warnings
        except UnicodeDecodeError:
            continue
    warnings.append("CSV 无法按 UTF-8/GB18030/GBK 解码，已回退 latin-1，中文可能乱码。")
    return raw.decode("latin-1", errors="replace"), "latin-1", warnings


def _sniff_delimiter(text: str) -> str:
    sample = text[:65536]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        return dialect.delimiter
    except csv.Error:
        return ","


def _resolve_sheet(sheet_names: list[str], sheet: str | int | None) -> tuple[str, list[str]]:
    warnings: list[str] = []
    if not sheet_names:
        raise DataLoadError("Excel 文件中没有工作表")
    if sheet is None:
        if len(sheet_names) > 1:
            warnings.append(
                "工作簿包含多个工作表：" + "、".join(sheet_names) + f"；未指定 options.sheet，已读取第一个：{sheet_names[0]}。"
            )
        return sheet_names[0], warnings
    if isinstance(sheet, int):
        try:
            return sheet_names[sheet], warnings
        except IndexError as exc:
            raise DataLoadError(f"工作表索引 {sheet} 越界，可用工作表：{'、'.join(sheet_names)}") from exc
    if sheet not in sheet_names:
        raise DataLoadError(f"未找到工作表 {sheet!r}，可用工作表：{'、'.join(sheet_names)}")
    return sheet, warnings


def _normalize_columns(frame: pd.DataFrame, warnings: list[str]) -> pd.DataFrame:
    names: list[str] = []
    seen: dict[str, int] = {}
    for index, raw_name in enumerate(frame.columns):
        name = str(raw_name).strip()
        if not name or name.lower().startswith("unnamed:"):
            name = f"列{index + 1}"
            warnings.append(f"第 {index + 1} 列缺少列名，已命名为 {name}。")
        count = seen.get(name, 0) + 1
        seen[name] = count
        if count > 1:
            new_name = f"{name}_{count}"
            warnings.append(f"列名 {name!r} 重复，第 {count} 个已重命名为 {new_name!r}。")
            name = new_name
        names.append(name)
    frame = frame.copy()
    frame.columns = names
    return frame


def _clean_frame(frame: pd.DataFrame, missing_tokens: Sequence[str], warnings: list[str]) -> pd.DataFrame:
    frame = frame.copy()
    empty_before = frame.shape[0]
    frame = frame.dropna(how="all")
    if frame.shape[0] < empty_before:
        warnings.append(f"已删除 {empty_before - frame.shape[0]} 行完全空白的记录。")

    # 全空列
    all_na_cols = [str(c) for c in frame.columns if frame[c].isna().all()]
    if all_na_cols:
        frame = frame.drop(columns=all_na_cols)
        warnings.append("已删除全为空值的列：" + "、".join(all_na_cols) + "。")

    # 字符串列：去空白 + 缺失值标记（兼容 pandas 2 的 object 与 pandas 3 的 str/StringDtype）
    tokens = {str(t).strip() for t in missing_tokens if str(t) != ""}
    for column in frame.columns:
        series = frame[column]
        if _is_text_like(series):
            stripped = series.astype("string").str.strip()
            stripped = stripped.mask(stripped.isin(tokens))
            stripped = stripped.mask(stripped.str.len() == 0)
            frame[column] = stripped.astype(object)
        elif series.dtype == bool:
            frame[column] = series.astype(object)
    return frame


def _is_text_like(series: pd.Series) -> bool:
    """判断列是否为文本类（兼容 pandas 2/3 的 object、str、StringDtype）。"""
    return bool(
        pd.api.types.is_object_dtype(series)
        or pd.api.types.is_string_dtype(series)
    ) and not pd.api.types.is_bool_dtype(series)


def _coerce_numeric_columns(frame: pd.DataFrame, warnings: list[str]) -> pd.DataFrame:
    frame = frame.copy()
    for column in frame.columns:
        series = frame[column]
        if not _is_text_like(series):
            continue
        non_missing = series.notna().sum()
        if non_missing == 0:
            continue
        converted = pd.to_numeric(series, errors="coerce")
        parsed = int(converted.notna().sum())
        if parsed / non_missing >= NUMBER_COERCE_RATIO:
            if parsed < non_missing:
                warnings.append(
                    f"列 {column!r} 中 {non_missing - parsed} 个非数值文本已按缺失处理（数值识别率 {parsed / non_missing:.1%}）。"
                )
            frame[column] = converted
    return frame


def _post_checks(frame: pd.DataFrame, warnings: list[str]) -> None:
    if frame.shape[0] == 0:
        raise DataLoadError("清洗后数据为空，无法分析。")
    if frame.shape[1] < 2:
        warnings.append("数据仅剩 1 列，无法进行分组/相关/回归分析。")
    missing_rate = float(frame.isna().to_numpy().mean())
    if missing_rate > 0.3:
        warnings.append(f"整体缺失单元格占比 {missing_rate:.1%}，分析结果需谨慎解释。")
    if frame.shape[1] > 200:
        warnings.append(f"变量数较多（{frame.shape[1]}），建议先筛选变量再分析。")


def load_bytes(
    data: bytes,
    filename: str,
    sheet: str | int | None = None,
    missing_tokens: Sequence[str] | None = None,
) -> LoadedData:
    """从内存字节加载 CSV/XLSX，供 CLI 与 FastAPI 复用。"""
    if len(data) == 0:
        raise DataLoadError("文件为空")
    if len(data) > MAX_BYTES:
        raise DataLoadError(f"文件超过 {MAX_BYTES // (1024 * 1024)} MB 限制")
    suffix = Path(filename).suffix.lower().lstrip(".")
    warnings: list[str] = []
    tokens = list(missing_tokens) if missing_tokens is not None else default_missing_tokens()

    if suffix == "csv":
        text, encoding, decode_warnings = _decode_csv(data)
        warnings.extend(decode_warnings)
        delimiter = _sniff_delimiter(text)
        try:
            frame = pd.read_csv(
                io.StringIO(text),
                sep=delimiter,
                engine="python",
                skipinitialspace=True,
                keep_default_na=True,
            )
        except Exception as exc:  # noqa: BLE001
            raise DataLoadError(f"CSV 解析失败：{exc}") from exc
        source = {
            "filename": Path(filename).name,
            "sha256": hashlib.sha256(data).hexdigest(),
            "size_bytes": len(data),
            "format": "csv",
            "encoding": encoding,
            "delimiter": delimiter,
            "sheet": None,
            "sheet_names": [],
        }
    elif suffix in {"xlsx", "xlsm"}:
        try:
            excel = pd.ExcelFile(io.BytesIO(data), engine="openpyxl")
        except Exception as exc:  # noqa: BLE001
            raise DataLoadError(f"Excel 解析失败：{exc}") from exc
        sheet_names = list(excel.sheet_names)
        resolved, sheet_warnings = _resolve_sheet(sheet_names, sheet)
        warnings.extend(sheet_warnings)
        try:
            frame = pd.read_excel(excel, sheet_name=resolved, engine="openpyxl", keep_default_na=True)
        except Exception as exc:  # noqa: BLE001
            raise DataLoadError(f"工作表 {resolved!r} 读取失败：{exc}") from exc
        source = {
            "filename": Path(filename).name,
            "sha256": hashlib.sha256(data).hexdigest(),
            "size_bytes": len(data),
            "format": "xlsx",
            "encoding": None,
            "delimiter": None,
            "sheet": resolved,
            "sheet_names": sheet_names,
        }
    elif suffix == "xls":
        raise DataLoadError("不支持旧版 .xls，请另存为 .xlsx 或导出为 CSV。")
    else:
        raise DataLoadError(f"不支持的文件类型：.{suffix}（仅支持 .csv / .xlsx）")

    frame = _normalize_columns(frame, warnings)
    frame = _clean_frame(frame, tokens, warnings)
    frame = _coerce_numeric_columns(frame, warnings)
    _post_checks(frame, warnings)
    source["n_rows"] = int(frame.shape[0])
    source["n_columns"] = int(frame.shape[1])
    return LoadedData(frame=frame.reset_index(drop=True), source=source, warnings=warnings)


def load_path(
    path: str | Path,
    sheet: str | int | None = None,
    missing_tokens: Sequence[str] | None = None,
) -> LoadedData:
    """从磁盘加载数据文件。"""
    path = Path(path)
    if not path.exists():
        raise DataLoadError(f"文件不存在：{path}")
    return load_bytes(path.read_bytes(), path.name, sheet=sheet, missing_tokens=missing_tokens)
