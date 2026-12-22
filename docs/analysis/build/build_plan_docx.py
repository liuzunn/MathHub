#!/usr/bin/env python3
"""Build the project-plan DOCX from docs/analysis/03-项目计划书.md.

Usage: python docs/analysis/build/build_plan_docx.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[3]
MD = ROOT / "docs" / "analysis" / "03-项目计划书.md"
IMG = ROOT / "docs" / "analysis" / "diagrams" / "analysis-architecture.png"
OUT = ROOT / "docs" / "analysis" / "MathHub-AI数据分析模块-项目计划书.docx"

EAST_BODY = "宋体"
EAST_HEAD = "黑体"
ASCII = "Times New Roman"


def set_font(run, size=11, bold=None, east=EAST_BODY, ascii_font=ASCII, color=None):
    run.font.name = ascii_font
    run.font.size = Pt(size)
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:ascii"), ascii_font)
    rfonts.set(qn("w:hAnsi"), ascii_font)
    rfonts.set(qn("w:eastAsia"), east)
    if bold is not None:
        run.font.bold = bold
    if color is not None:
        run.font.color.rgb = RGBColor(*color)


def style_font(style, size, east=EAST_BODY, ascii_font=ASCII, bold=False, color=(0x1f, 0x1f, 0x2e)):
    style.font.name = ascii_font
    style.font.size = Pt(size)
    style.font.bold = bold
    style.font.color.rgb = RGBColor(*color)
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:ascii"), ascii_font)
    rfonts.set(qn("w:hAnsi"), ascii_font)
    rfonts.set(qn("w:eastAsia"), east)


def add_page_number(paragraph):
    run = paragraph.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_end)


def add_toc_field(paragraph):
    run = paragraph.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = 'TOC \\o "1-2" \\h \\z \\u'
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    txt = OxmlElement("w:t")
    txt.text = "打开后右键选择“更新域”生成目录"
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_sep)
    run._r.append(txt)
    run._r.append(fld_end)


def add_cover(doc):
    for _ in range(4):
        doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("MathHub 智能数据分析模块")
    set_font(r, size=26, bold=True, east=EAST_HEAD)
    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r2 = p2.add_run("项 目 计 划 书")
    set_font(r2, size=30, bold=True, east=EAST_HEAD)
    doc.add_paragraph()
    p3 = doc.add_paragraph()
    p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r3 = p3.add_run("—— 类 SPSS 的 AI 自动数据分析能力 · Phase 12 提案 ——")
    set_font(r3, size=13, east=EAST_BODY)
    for _ in range(5):
        doc.add_paragraph()
    for line in ["文档版本：v0.2（立项草案，已按复核意见修订）", "编制日期：2026-11-30", "编制单位：MathHub 项目组"]:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        set_font(p.add_run(line), size=12)
    doc.add_page_break()


def add_header_footer(doc):
    section = doc.sections[0]
    header = section.header
    hp = header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    set_font(hp.add_run("MathHub · AI 数据分析模块项目计划书"), size=9, color=(0x77, 0x77, 0x88))
    footer = section.footer
    fp = footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_font(fp.add_run("第 "), size=9)
    add_page_number(fp)
    set_font(fp.add_run(" 页"), size=9)


def clean_inline(text):
    text = text.replace("**", "").replace("`", "")
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    return text.strip()


def add_runs_with_bold(paragraph, text, size=11):
    text = clean_inline(text)
    if not text:
        return
    for index, part in enumerate(re.split(r"(\*\*[^*]+\*\*)", text)):
        if not part:
            continue
        bold = part.startswith("**") and part.endswith("**")
        set_font(paragraph.add_run(part.strip("*")), size=size, bold=bold or None)


def shade_cell(cell, color="F2F1FA"):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color)
    tc_pr.append(shd)


def add_table(doc, rows):
    rows = [r for r in rows if not all(set(c) <= set("-: ") for c in r)]
    if not rows:
        return
    width = max(len(r) for r in rows)
    table = doc.add_table(rows=len(rows), cols=width)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    # repeat the header row when a table spans pages
    tr_pr = table.rows[0]._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)
    for i, row in enumerate(rows):
        for j in range(width):
            cell = table.cell(i, j)
            cell.text = ""
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            value = row[j] if j < len(row) else ""
            add_runs_with_bold(p, value, size=9)
            if i == 0:
                for run in p.runs:
                    run.font.bold = True
                shade_cell(cell)
    doc.add_paragraph()


def add_image(doc, alt):
    if not IMG.exists():
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(str(IMG), width=Inches(6.1))
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_font(cap.add_run(alt or "图 1 架构图"), size=9, color=(0x66, 0x66, 0x77))


def parse_markdown(doc):
    lines = MD.read_text(encoding="utf-8").splitlines()
    i = 0
    mermaid_count = 0
    while i < len(lines):
        line = lines[i].rstrip()
        stripped = line.strip()
        if stripped.startswith("```"):
            block = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                block.append(lines[i])
                i += 1
            i += 1
            body = "\n".join(block)
            if body.lstrip().startswith("flowchart") or body.lstrip().startswith("graph"):
                add_image(doc, "图 1  AI 智能数据分析模块架构（Phase 12，最小改动）")
            elif body.lstrip().startswith("gantt"):
                p = doc.add_paragraph()
                add_runs_with_bold(p, "（排期甘特图详见 Markdown 版；里程碑与排期以第 6 节表格为准。）", size=9)
            else:
                p = doc.add_paragraph()
                set_font(p.add_run(body[:2000]), size=9, ascii_font="Consolas", east=EAST_BODY)
                p.paragraph_format.left_indent = Cm(0.6)
            continue
        if not stripped:
            i += 1
            continue
        if stripped in ("---", "***"):
            i += 1
            continue
        if stripped.startswith("!["):
            m = re.match(r"!\[([^\]]*)\]\([^)]*\)", stripped)
            add_image(doc, m.group(1) if m else "")
            i += 1
            continue
        if stripped.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                rows.append(cells)
                i += 1
            add_table(doc, rows)
            continue
        if stripped.startswith("#"):
            level = len(stripped) - len(stripped.lstrip("#"))
            text = clean_inline(stripped[level:].strip())
            if level <= 1:
                i += 1
                continue
            target = doc.add_heading(level=min(level - 1, 3))
            set_font(target.add_run(text), size={2: 16, 3: 14, 4: 12}.get(level, 12), bold=True, east=EAST_HEAD)
            target.paragraph_format.space_before = Pt(12)
            target.paragraph_format.space_after = Pt(6)
            i += 1
            continue
        if stripped.startswith("> "):
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.8)
            set_font(p.add_run(clean_inline(stripped[2:])), size=9, color=(0x55, 0x55, 0x66))
            i += 1
            continue
        m = re.match(r"^(\d+)\.\s+(.*)$", stripped)
        if m:
            # manual numbering: python-docx List Number continues across lists
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.74)
            p.paragraph_format.first_line_indent = Cm(-0.74)
            p.paragraph_format.space_after = Pt(2)
            add_runs_with_bold(p, f"{m.group(1)}. {m.group(2)}")
            i += 1
            continue
        if stripped.startswith("- "):
            p = doc.add_paragraph(style="List Bullet")
            add_runs_with_bold(p, stripped[2:])
            i += 1
            continue
        p = doc.add_paragraph()
        p.paragraph_format.first_line_indent = Pt(22)
        p.paragraph_format.line_spacing = 1.4
        add_runs_with_bold(p, stripped)
        i += 1


def add_toc_page(doc):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    set_font(p.add_run("目  录"), size=18, bold=True, east=EAST_HEAD)
    p.paragraph_format.space_after = Pt(10)
    for line in MD.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("## ") and not stripped.startswith("### "):
            para = doc.add_paragraph()
            para.paragraph_format.space_after = Pt(1)
            set_font(para.add_run(clean_inline(stripped[3:])), size=10.5, bold=True)
        elif stripped.startswith("### "):
            para = doc.add_paragraph()
            para.paragraph_format.left_indent = Cm(0.7)
            para.paragraph_format.space_after = Pt(0)
            set_font(para.add_run(clean_inline(stripped[4:])), size=9.5, color=(0x44, 0x44, 0x55))
    doc.add_page_break()


def main():
    doc = Document()
    doc.core_properties.title = "MathHub AI 数据分析模块项目计划书"
    doc.core_properties.author = "MathHub 项目组"
    doc.core_properties.subject = "Phase 12 立项草案"

    style_font(doc.styles["Normal"], 11)
    for name, size in (("Heading 1", 16), ("Heading 2", 14), ("Heading 3", 12)):
        try:
            style_font(doc.styles[name], size, east=EAST_HEAD, bold=True)
        except KeyError:
            pass

    section = doc.sections[0]
    section.top_margin = Cm(2.4)
    section.bottom_margin = Cm(2.2)
    section.left_margin = Cm(2.6)
    section.right_margin = Cm(2.4)

    add_header_footer(doc)
    add_cover(doc)
    add_toc_page(doc)
    parse_markdown(doc)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT))
    print(f"WROTE {OUT}")


if __name__ == "__main__":
    main()
