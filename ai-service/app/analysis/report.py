"""Word 报告生成：中文三线表、表题表注、显著性星号、可复现信息。

采用 python-docx 直接构造 OOXML：
* 正文中文宋体（w:eastAsia="宋体"）+ 西文 Times New Roman；
* 标题中文黑体，三线表仅保留顶线、表头下线、底线；
* 每个分析一张（或多张）三线表，表题在上、表注在下；
* 结论文字默认由确定性模板生成，支持注入 ConclusionProvider（LLM 钩子）；
* 批 B §1.2：result 文档含非空 `interpretation` 时，在「结论」前插入
  「AI 解读（仅供参考，需人工核对）」一节，统计表/表注/数值保持不变；
  无解读时报告与批 A 完全一致。
"""
from __future__ import annotations

import base64
import io
import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from .formatting import fmt, format_p
from .llm import ConclusionProvider, compose_conclusion

BODY_EAST_ASIA = "宋体"
HEADING_EAST_ASIA = "黑体"
ASCII_FONT = "Times New Roman"

# 批 B §1.2：result 文档含非空 interpretation 时，在「结论」前插入该节。
AI_INTERPRETATION_SECTION = "AI 解读（仅供参考，需人工核对）"


# ---------------------------------------------------------------------------
# OOXML 基础工具
# ---------------------------------------------------------------------------
def _set_run_font(run, size: float | None = None, bold: bool | None = None,
                  east_asia: str = BODY_EAST_ASIA, ascii_font: str = ASCII_FONT,
                  color: RGBColor | None = None) -> None:
    run.font.name = ascii_font
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    if color is not None:
        run.font.color.rgb = color
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:ascii"), ascii_font)
    rfonts.set(qn("w:hAnsi"), ascii_font)
    rfonts.set(qn("w:eastAsia"), east_asia)
    rfonts.set(qn("w:cs"), ascii_font)


def _set_style_font(style, size: float, bold: bool = False,
                    east_asia: str = BODY_EAST_ASIA, ascii_font: str = ASCII_FONT) -> None:
    style.font.name = ascii_font
    style.font.size = Pt(size)
    style.font.bold = bold
    style.font.color.rgb = RGBColor(0, 0, 0)
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:ascii"), ascii_font)
    rfonts.set(qn("w:hAnsi"), ascii_font)
    rfonts.set(qn("w:eastAsia"), east_asia)
    rfonts.set(qn("w:cs"), ascii_font)


def _set_cell_border(cell, edge: str, size_eighths: int, color: str = "000000") -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_borders = tc_pr.find(qn("w:tcBorders"))
    if tc_borders is None:
        tc_borders = OxmlElement("w:tcBorders")
        tc_pr.append(tc_borders)
    element = OxmlElement(f"w:{edge}")
    element.set(qn("w:val"), "single")
    element.set(qn("w:sz"), str(size_eighths))
    element.set(qn("w:space"), "0")
    element.set(qn("w:color"), color)
    tc_borders.append(element)


def _apply_three_line(table) -> None:
    """三线表：表格上下粗线 + 表头下细线，无竖线/内部横线。"""
    tbl_pr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        element = OxmlElement(f"w:{edge}")
        if edge in {"top", "bottom"}:
            element.set(qn("w:val"), "single")
            element.set(qn("w:sz"), "12")  # 1.5pt
            element.set(qn("w:space"), "0")
            element.set(qn("w:color"), "000000")
        else:
            element.set(qn("w:val"), "none")
            element.set(qn("w:sz"), "0")
            element.set(qn("w:space"), "0")
            element.set(qn("w:color"), "auto")
        borders.append(element)
    tbl_pr.append(borders)


def _repeat_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    header = OxmlElement("w:tblHeader")
    header.set(qn("w:val"), "true")
    tr_pr.append(header)
    cant_split = OxmlElement("w:cantSplit")
    tr_pr.append(cant_split)


def _add_page_number_footer(section) -> None:
    paragraph = section.footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run("第 ")
    _set_run_font(run, 9)
    field_run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = "PAGE"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    field_run._r.append(begin)
    field_run._r.append(instr)
    field_run._r.append(end)
    _set_run_font(field_run, 9)
    run = paragraph.add_run(" 页")
    _set_run_font(run, 9)


# ---------------------------------------------------------------------------
# 文档级配置
# ---------------------------------------------------------------------------
def _configure_document(document: Document) -> None:
    section = document.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.54)
    section.bottom_margin = Cm(2.54)
    section.left_margin = Cm(2.8)
    section.right_margin = Cm(2.8)
    _add_page_number_footer(section)

    normal = document.styles["Normal"]
    _set_style_font(normal, 10.5, bold=False)
    paragraph_format = normal.paragraph_format
    paragraph_format.line_spacing = 1.3
    paragraph_format.space_after = Pt(3)
    paragraph_format.space_before = Pt(0)

    for name, size in (("Heading 1", 15.0), ("Heading 2", 12.5), ("Heading 3", 11.0)):
        style = document.styles[name]
        _set_style_font(style, size, bold=True, east_asia=HEADING_EAST_ASIA)
        style.paragraph_format.space_before = Pt(12 if name == "Heading 1" else 8)
        style.paragraph_format.space_after = Pt(6)
        style.paragraph_format.line_spacing = 1.2
        style.paragraph_format.keep_with_next = True


def _body_paragraph(document: Document, text: str, *, indent: bool = True,
                    bold: bool = False, size: float = 10.5,
                    align=WD_ALIGN_PARAGRAPH.JUSTIFY) -> Any:
    paragraph = document.add_paragraph()
    paragraph.alignment = align
    if indent:
        paragraph.paragraph_format.first_line_indent = Pt(size * 2)
    run = paragraph.add_run(text)
    _set_run_font(run, size, bold=bold)
    return paragraph


def _bullet_paragraph(document: Document, text: str, size: float = 10.0) -> Any:
    paragraph = document.add_paragraph(style="List Bullet")
    paragraph.paragraph_format.line_spacing = 1.2
    paragraph.paragraph_format.space_after = Pt(2)
    run = paragraph.add_run(text)
    _set_run_font(run, size)
    return paragraph


def _heading(document: Document, text: str, level: int = 1) -> Any:
    heading = document.add_heading(level=level)
    heading.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run = heading.add_run(text)
    _set_run_font(run, {1: 15.0, 2: 12.5, 3: 11.0}.get(level, 11.0), bold=True, east_asia=HEADING_EAST_ASIA)
    return heading


# ---------------------------------------------------------------------------
# 三线表
# ---------------------------------------------------------------------------
def _add_table(document: Document, table_desc: dict[str, Any]) -> None:
    caption = document.add_paragraph()
    caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption.paragraph_format.space_before = Pt(6)
    caption.paragraph_format.space_after = Pt(3)
    caption.paragraph_format.keep_with_next = True
    run = caption.add_run(str(table_desc.get("caption") or ""))
    _set_run_font(run, 9.5, bold=True, east_asia=BODY_EAST_ASIA)

    columns = [str(column) for column in table_desc.get("columns", [])]
    rows = table_desc.get("rows", [])
    if not columns:
        return
    table = document.add_table(rows=1, cols=len(columns))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    _apply_three_line(table)
    font_size = 8.0 if len(columns) >= 8 else 9.0
    header_cells = table.rows[0].cells
    for index, column in enumerate(columns):
        cell = header_cells[index]
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        paragraph = cell.paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.space_after = Pt(1)
        paragraph.paragraph_format.space_before = Pt(1)
        run = paragraph.add_run(column)
        _set_run_font(run, font_size, bold=True)
        _set_cell_border(cell, "bottom", 6)
    _repeat_header(table.rows[0])
    for row_values in rows:
        row = table.add_row()
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        for index, value in enumerate(row_values):
            cell = row.cells[index]
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            paragraph = cell.paragraphs[0]
            paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT if index == 0 else WD_ALIGN_PARAGRAPH.CENTER
            paragraph.paragraph_format.space_after = Pt(1)
            paragraph.paragraph_format.space_before = Pt(1)
            run = paragraph.add_run(str(value))
            _set_run_font(run, font_size)
    note_text = str(table_desc.get("note") or "").strip()
    if note_text:
        note = document.add_paragraph()
        note.alignment = WD_ALIGN_PARAGRAPH.LEFT
        note.paragraph_format.space_before = Pt(2)
        note.paragraph_format.space_after = Pt(8)
        note.paragraph_format.line_spacing = 1.1
        if not note_text.startswith("注"):
            note_text = "注：" + note_text
        run = note.add_run(note_text)
        _set_run_font(run, 8.5, color=RGBColor(0x40, 0x40, 0x40))


# ---------------------------------------------------------------------------
# 各章节
# ---------------------------------------------------------------------------
def _title_block(document: Document, document_data: dict[str, Any]) -> None:
    report = document_data.get("report") or {}
    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_before = Pt(24)
    title.paragraph_format.space_after = Pt(6)
    run = title.add_run(str(report.get("title") or "数据分析报告"))
    _set_run_font(run, 20, bold=True, east_asia=HEADING_EAST_ASIA)

    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.paragraph_format.space_after = Pt(10)
    run = subtitle.add_run(str(report.get("subtitle") or "AI 智能数据分析报告"))
    _set_run_font(run, 12, bold=False)

    meta_lines = []
    if report.get("organization"):
        meta_lines.append(str(report["organization"]))
    if report.get("author"):
        meta_lines.append("撰写：" + str(report["author"]))
    meta_lines.append("生成日期：" + date.today().isoformat())
    for line in meta_lines:
        paragraph = document.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.space_after = Pt(2)
        run = paragraph.add_run(line)
        _set_run_font(run, 10.5)

    divider = document.add_paragraph()
    divider.paragraph_format.space_before = Pt(12)
    divider.paragraph_format.space_after = Pt(6)
    paragraph_properties = divider._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), "000000")
    borders.append(bottom)
    paragraph_properties.append(borders)


def _section_dataset(document: Document, document_data: dict[str, Any]) -> None:
    _heading(document, "一、数据概况", 1)
    dataset = document_data.get("dataset") or {}
    meta = document_data.get("meta") or {}
    source = meta.get("input") or {}
    filename = source.get("filename") or "未知文件"
    sheet = source.get("sheet")
    sheet_text = f"（工作表：{sheet}）" if sheet else ""
    counts = dataset.get("counts") or {}
    _body_paragraph(
        document,
        f"本次分析基于文件“{filename}”{sheet_text}，有效样本 N={dataset.get('n_rows', 0)}，"
        f"变量数 {dataset.get('n_columns', 0)}，整体缺失单元格占比 {float(dataset.get('missing_rate') or 0) * 100:.2f}%，"
        f"完整记录 {dataset.get('n_complete_rows', 0)} 条。变量类型分布为：连续变量 {counts.get('continuous', 0)} 个、"
        f"名义变量 {counts.get('nominal', 0)} 个、有序变量 {counts.get('ordinal', 0)} 个、"
        f"ID 变量 {counts.get('id', 0)} 个、文本变量 {counts.get('text', 0)} 个。",
    )
    _heading(document, "1.1 数据质量与适用性检查", 2)
    warnings = (dataset.get("warnings") or []) + (meta.get("warnings") or [])
    seen: set[str] = set()
    unique_warnings = []
    for warning in warnings:
        if warning not in seen:
            seen.add(warning)
            unique_warnings.append(warning)
    if unique_warnings:
        _body_paragraph(document, "引擎在读取与变量识别阶段给出以下提示，解释结果时需一并考虑：", indent=True)
        for warning in unique_warnings[:20]:
            _bullet_paragraph(document, str(warning))
    else:
        _body_paragraph(document, "未发现明显的样本量、缺失值或变量类型问题。", indent=True)


def _section_methods(document: Document, document_data: dict[str, Any]) -> None:
    _heading(document, "二、分析方法", 1)
    _body_paragraph(
        document,
        "本报告的全部统计量与 p 值由确定性统计引擎计算（numpy/pandas 实现，不依赖 LLM，也不依赖 scipy），"
        "LLM 仅作为可选文字润色钩子且不得修改数值。显著性标记规则为：*** p<0.001，** p<0.01，* p<0.05；"
        "未标注星号表示 p≥0.05。参数检验均先检查方差齐性或正态性等假设，并在结果中给出提示。",
    )
    results = document_data.get("results") or []
    if not results:
        return
    _heading(document, "2.1 本次使用的统计方法", 2)
    for index, result in enumerate(results, start=1):
        description = result.get("method_description") or ""
        rationale = result.get("plan_rationale") or ""
        text = f"（{index}）{result.get('method_label')}：{description}"
        if rationale:
            text += f" 选择依据：{rationale}"
        _body_paragraph(document, text, indent=True)


def _section_results(document: Document, document_data: dict[str, Any],
                     provider: ConclusionProvider | None) -> None:
    _heading(document, "三、分析结果", 1)
    results = document_data.get("results") or []
    for index, result in enumerate(results, start=1):
        _heading(document, f"3.{index}  {result.get('title')}", 2)
        description = result.get("method_description") or ""
        if description:
            _body_paragraph(document, "方法说明：" + str(description), indent=True)
        for table_desc in result.get("tables") or []:
            _add_table(document, table_desc)
        warnings = result.get("warnings") or []
        if warnings:
            warning_paragraph = document.add_paragraph()
            warning_paragraph.paragraph_format.space_after = Pt(4)
            warning_paragraph.paragraph_format.left_indent = Cm(0.4)
            run = warning_paragraph.add_run("假设检查提示：" + "；".join(str(w) for w in warnings))
            _set_run_font(run, 9.0, color=RGBColor(0x9C, 0x27, 0x00))
        conclusion = compose_conclusion(result, provider)
        if conclusion:
            paragraph = document.add_paragraph()
            paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            paragraph.paragraph_format.first_line_indent = Pt(21)
            paragraph.paragraph_format.space_before = Pt(4)
            run = paragraph.add_run("结论：" + conclusion)
            _set_run_font(run, 10.5, bold=False)


def _interpretation_text(document_data: dict[str, Any]) -> str:
    """读取可选的 AI 解读文本；非字符串或空白一律视为没有解读。"""
    raw = document_data.get("interpretation")
    if not isinstance(raw, str):
        return ""
    return raw.strip()


def _interpretation_paragraphs(text: str) -> list[str]:
    """按换行拆分模型输出的段落（空行/单换行都视为分段），忽略空白行。"""
    return [line.strip() for line in re.split(r"\r?\n", text) if line.strip()]


def _section_ai_interpretation(document: Document, text: str, number: str = "四") -> None:
    """批 B 增量章节：AI 解读（仅供参考，需人工核对）。

    只追加文字段落，不改动任何统计表、表注与数值；无解读时本函数不会被调用。
    """
    _heading(document, f"{number}、{AI_INTERPRETATION_SECTION}", 1)
    for paragraph_text in _interpretation_paragraphs(text):
        _body_paragraph(document, paragraph_text)


def _section_conclusion(document: Document, document_data: dict[str, Any], number: str = "四") -> None:
    _heading(document, f"{number}、结论与建议", 1)
    summary = document_data.get("summary") or {}
    findings = summary.get("significant_findings") or []
    if findings:
        _body_paragraph(document, "综合各项分析，主要发现如下：", indent=True)
        for index, finding in enumerate(findings, start=1):
            paragraph = document.add_paragraph()
            paragraph.paragraph_format.left_indent = Cm(0.6)
            paragraph.paragraph_format.first_line_indent = Pt(0)
            paragraph.paragraph_format.space_after = Pt(2)
            run = paragraph.add_run(f"{index}. {finding}")
            _set_run_font(run, 10.0)
    else:
        _body_paragraph(document, "本次分析未发现达到 a=0.05 显著水平的差异或关联，建议检查样本量与变量测量质量。", indent=True)
    _body_paragraph(
        document,
        "建议：优先关注效应量较大且统计显著的结果，并结合专业背景判断其实际意义；"
        "对于方差不齐或偏离正态的变量，本报告已采用 Welch 校正或非参数检验作为对照；"
        "若需推广到更大总体，建议扩大样本并采用概率抽样；后续研究可进一步建立结构方程或中介模型。",
    )


def _section_limitations(document: Document, document_data: dict[str, Any], number: str = "五") -> None:
    _heading(document, f"{number}、研究局限", 1)
    limitations = document_data.get("limitations") or []
    for limitation in limitations:
        _bullet_paragraph(document, str(limitation), size=10.0)


def _variable_summary(variable: dict[str, Any]) -> str:
    if variable.get("type") == "text":
        return "长文本，不参与统计推断"
    if variable.get("type") == "id":
        return "唯一标识，已从分析中排除"
    if variable.get("levels"):
        levels = variable["levels"][:3]
        text = "；".join(f"{item['value']} {item['count']}（{item['percent']}%）" for item in levels)
        if len(variable["levels"]) > 3:
            text += " 等"
        return text
    stats = variable.get("stats") or {}
    if stats.get("mean") is not None:
        return f"均值 {fmt(stats['mean'], 2)}，标准差 {fmt(stats.get('sd'), 2)}"
    return "—"


def _appendix_variables(document: Document, document_data: dict[str, Any]) -> None:
    document.add_page_break()
    _heading(document, "附录 A 变量字典", 1)
    _body_paragraph(
        document,
        "下表列出全部变量、自动识别的类型/角色、有效样本与描述统计，便于复核变量编码与缺失处理。",
    )
    variables = (document_data.get("dataset") or {}).get("variables") or []
    rows = []
    for variable in variables:
        rows.append([
            str(variable.get("name")),
            str(variable.get("type_label")),
            str(variable.get("role_label")),
            str(variable.get("n_valid")),
            f"{float(variable.get('missing_rate') or 0) * 100:.1f}%",
            str(variable.get("unique")),
            _variable_summary(variable),
        ])
    _add_table(document, {
        "caption": "表 A1  变量字典与描述统计",
        "columns": ["变量", "类型", "角色", "有效N", "缺失率", "唯一值", "统计摘要 / 主要类别"],
        "rows": rows,
        "note": "注：类型与角色由引擎自动识别并可在 options 中显式覆盖；缺失率=缺失数/N。",
    })


def _appendix_reproducibility(document: Document, document_data: dict[str, Any]) -> None:
    _heading(document, "附录 B 可复现信息", 1)
    reproducibility = document_data.get("reproducibility") or {}
    meta = document_data.get("meta") or {}
    source = meta.get("input") or {}
    rows = [
        ["输入文件", str(source.get("filename"))],
        ["输入文件 SHA-256", str(reproducibility.get("input_sha256"))],
        ["文件大小（字节）", str(reproducibility.get("input_size_bytes"))],
        ["工作表", str(source.get("sheet") or "不适用（CSV）")],
        ["生成时间", str(reproducibility.get("generated_at"))],
        ["工具与版本", f"{meta.get('tool', {}).get('name')} {reproducibility.get('tool_version')}"],
        ["结果 Schema", str(reproducibility.get("schema_version"))],
        ["Python", str(reproducibility.get("python_version"))],
        ["NumPy", str(reproducibility.get("numpy_version"))],
        ["pandas", str(reproducibility.get("pandas_version"))],
        ["分析计划来源", str((document_data.get("plan") or {}).get("source"))],
        ["分析数量", str((document_data.get("summary") or {}).get("n_analyses"))],
        ["三线表数量", str((document_data.get("summary") or {}).get("n_tables"))],
        ["复现命令", "python -m analysis demo（完整命令见 README 第 11 节）"],
    ]
    _add_table(document, {
        "caption": "表 B1  可复现性元数据",
        "columns": ["项目", "值"],
        "rows": rows,
        "note": "注：输入文件哈希用于确认两次分析使用完全相同的数据；报告与 result.json 由同一结果文档生成，数值一致。",
    })
    _body_paragraph(
        document,
        "如需完全一致的结果，请保持 Python/NumPy/pandas 版本与输入文件哈希不变。",
    )


# ---------------------------------------------------------------------------
# 对外接口
# ---------------------------------------------------------------------------
def build_document(document_data: dict[str, Any], provider: ConclusionProvider | None = None) -> Document:
    """根据 result 文档构造 python-docx Document。"""
    document = Document()
    _configure_document(document)
    report = document_data.get("report") or {}
    properties = document.core_properties
    properties.title = str(report.get("title") or "数据分析报告")
    properties.author = str(report.get("author") or "MathHub AI Analysis POC")
    properties.subject = "AI 智能数据分析 POC 报告"
    properties.comments = "由确定性统计引擎生成；数值与 result.json 一致。"

    _title_block(document, document_data)
    _section_dataset(document, document_data)
    _section_methods(document, document_data)
    _section_results(document, document_data, provider)
    # 批 B §1.2：有 AI 解读时在「结论」前插入 AI 段并顺延后续章节编号；
    # 无解读时章节编号与批 A 完全一致。
    interpretation = _interpretation_text(document_data)
    if interpretation:
        _section_ai_interpretation(document, interpretation, "四")
        _section_conclusion(document, document_data, "五")
        _section_limitations(document, document_data, "六")
    else:
        _section_conclusion(document, document_data, "四")
        _section_limitations(document, document_data, "五")
    _appendix_variables(document, document_data)
    _appendix_reproducibility(document, document_data)
    return document


def build_report(document_data: dict[str, Any], output_path: str | Path,
                 provider: ConclusionProvider | None = None) -> Path:
    """生成 Word 报告并写入磁盘。"""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    document = build_document(document_data, provider=provider)
    document.save(str(output_path))
    return output_path


def build_report_bytes(document_data: dict[str, Any], provider: ConclusionProvider | None = None) -> bytes:
    """生成 Word 报告字节串（供 FastAPI 返回）。"""
    document = build_document(document_data, provider=provider)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def build_report_base64(document_data: dict[str, Any], provider: ConclusionProvider | None = None) -> str:
    return base64.b64encode(build_report_bytes(document_data, provider=provider)).decode("ascii")
