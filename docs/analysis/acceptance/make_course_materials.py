#!/usr/bin/env python3
"""Generate demo course materials for the Phase 12 acceptance import (DOCX + PPTX)."""
from __future__ import annotations

import sys
from pathlib import Path

from docx import Document
from docx.shared import Pt
from pptx import Presentation
from pptx.util import Inches, Pt as PptPt

OUT = Path(__file__).resolve().parent / "course-materials"
OUT.mkdir(parents=True, exist_ok=True)


def docx_linear() -> None:
    doc = Document()
    doc.add_heading("线性规划建模与灵敏度分析", level=0)
    doc.add_paragraph("数学建模方法与实践课程讲义 · 第 3 讲")
    doc.add_heading("一、线性规划模型的三要素", level=1)
    doc.add_paragraph("线性规划模型由决策变量、目标函数和约束条件组成。决策变量表示需要确定的未知量；目标函数是决策变量的线性函数，要求最大化或最小化；约束条件由线性等式或线性不等式表示。所有变量通常要求非负。")
    doc.add_heading("二、建模步骤", level=1)
    for item in [
        "1. 明确问题目标，判断是最大化收益还是最小化成本。",
        "2. 设定决策变量，并说明其现实含义与单位。",
        "3. 写出目标函数，确保每一项的量纲和方向正确。",
        "4. 列出资源、需求、比例等约束，检查是否遗漏非负约束。",
        "5. 检查模型是否为线性；若存在乘积、分段或整数变量，需要改用整数规划或非线性规划。",
        "6. 求解模型并对结果做合理性检验，必要时进行灵敏度分析。",
    ]:
        doc.add_paragraph(item)
    doc.add_heading("三、标准形与单纯形法", level=1)
    doc.add_paragraph("线性规划的标准形要求目标函数最大化、约束全部为等式、右端项非负、变量非负。可以通过引入松弛变量把小于等于约束化为等式，通过减去剩余变量并引入人工变量处理大于等于约束。单纯形法从一个基本可行解出发，沿可行域的顶点迭代，直到检验数满足最优性条件。")
    doc.add_heading("四、灵敏度分析", level=1)
    doc.add_paragraph("灵敏度分析研究参数变化对最优解和最优目标值的影响，常用内容包括：目标函数系数变化范围、约束右端项变化范围、影子价格、约束系数变化以及新增变量或约束的影响。影子价格表示右端项每增加一个单位时最优目标值的边际变化，是资源定价与决策解释的重要依据。")
    doc.add_paragraph("在论文中报告灵敏度分析时，应给出参数变化区间、最优解是否改变、目标值变化方向，并结合实际背景解释其管理含义，而不能只罗列计算表。")
    doc.add_heading("五、建模案例：生产计划", level=1)
    doc.add_paragraph("某工厂生产甲、乙两种产品，每件利润分别为 40 元和 30 元，消耗两种资源。设 x1、x2 为两种产品产量，则可建立最大化 40x1+30x2 的线性规划模型，并分别写出资源约束、非负约束。求解后可进一步分析资源影子价格，判断增加哪种资源最有利于提高利润。")
    doc.save(str(OUT / "线性规划建模与灵敏度分析.docx"))


def docx_spss() -> None:
    doc = Document()
    doc.add_heading("SPSS 问卷数据分析流程与报告规范", level=0)
    doc.add_paragraph("数据分析方法课程资料 · 问卷与量表分析操作指引")
    doc.add_heading("一、数据准备", level=1)
    doc.add_paragraph("导入问卷数据后，先检查样本量、缺失值、异常值和反向题。把变量区分为名义变量、有序变量与连续变量；量表题通常按 Likert 5 点或 7 点计分，反向题需要先重新编码。")
    doc.add_heading("二、信度与效度", level=1)
    doc.add_paragraph("信度常用 Cronbach α 衡量，一般要求 α 大于 0.7；同时报告删除某题后的 α 与校正项总相关。效度分析先用 KMO 和 Bartlett 球形检验判断是否适合做因子分析，KMO 大于 0.7 通常认为适合。需要强调：α 高只说明内部一致性较好，不能单独证明单维性。")
    doc.add_heading("三、差异检验与相关回归", level=1)
    doc.add_paragraph("两组连续变量比较使用独立样本 t 检验，多组比较使用单因素方差分析；分类变量之间使用卡方检验；不满足正态性时改用 Mann-Whitney U 或 Kruskal-Wallis 检验。相关分析区分 Pearson 与 Spearman，回归分析需报告 R 方、调整 R 方、F 值、系数、标准误、t 值与 p 值，并检查多重共线性。")
    doc.add_heading("四、结果报告", level=1)
    doc.add_paragraph("统计结果使用三线表呈现：顶线、表头线、底线，无竖线。表题放在表格上方，表注说明显著性水平、样本量与缺失处理。正文先说明方法选择依据与假设检查，再报告统计量、p 值和效应量，最后给出不超过数据支持范围的结论。")
    doc.add_heading("五、AI 辅助分析的使用边界", level=1)
    doc.add_paragraph("AI 可以帮助选择方法和组织文字，但统计数值必须由确定性统计引擎计算。使用 AI 解读时需要人工核对数字、方向与显著性，并在报告中披露 AI 使用范围。")
    doc.save(str(OUT / "SPSS问卷数据分析流程.docx"))


def pptx_writing() -> None:
    prs = Presentation()
    slides = [
        ("数学建模论文写作规范", "从摘要到参考文献的完整结构 · 课程资料"),
        ("一、论文整体结构", "标题、摘要、关键词；问题重述；模型假设；符号说明；模型建立与求解；结果分析与检验；模型评价与推广；参考文献；附录。"),
        ("二、摘要写作要点", "摘要应包含问题、方法、主要结果和结论四要素，通常 300–500 字；不写背景套话，不出现未定义符号；关键词 3–5 个。"),
        ("三、模型与求解的表达", "先说明假设及其合理性，再定义符号并保持全文一致；模型公式编号；求解过程给出算法或软件实现要点；结果用三线表或图呈现。"),
        ("四、结果检验与灵敏度分析", "报告误差、残差或拟合优度；对关键参数做灵敏度分析，说明结果稳定性；避免把相关关系写成因果关系。"),
        ("五、格式与学术规范", "统一字体、行距、图表编号与引用格式；图表要有标题与来源说明；参考文献只列真实引用过的文献；AI 辅助写作需在文末披露使用范围。"),
    ]
    for title, body in slides:
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = title
        slide.placeholders[1].text = body
    prs.save(str(OUT / "数学建模论文写作规范.pptx"))


def main() -> int:
    docx_linear()
    docx_spss()
    pptx_writing()
    for path in sorted(OUT.iterdir()):
        print(path.name, path.stat().st_size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
