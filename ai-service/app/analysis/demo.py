"""演示配置：sample_questionnaire.csv 的确定性分析计划。

demo 会让 12 类分析方法全部跑通，并保证主要检验显著，便于展示与验收。
"""
from __future__ import annotations

from typing import Any

NUMERIC = [
    "成绩",
    "满意度",
    "每周学习时长",
    "前测成绩",
    "后测成绩",
    "学习动机得分",
    "学习策略得分",
]
CATEGORICAL = ["性别", "年级", "专业", "是否使用AI"]

DEMO_OPTIONS: dict[str, Any] = {
    "report": {
        "title": "大学生学习动机、学习策略与学业表现调查分析",
        "subtitle": "AI 智能数据分析 · 最小验证原型（POC）演示报告",
        "organization": "MathHub 数据分析原型",
        "author": "MathHub AI Analysis POC",
    },
    "scales": [
        {"name": "学习动机", "items": ["Q1", "Q2", "Q3", "Q4"]},
        {"name": "学习策略", "items": ["Q5", "Q6", "Q7", "Q8"]},
    ],
    "variable_types": {"建议": "text", "学习动机得分": "continuous", "学习策略得分": "continuous"},
    "roles": {"建议": "text"},
    "level_orders": {
        "性别": ["男", "女"],
        "年级": ["大一", "大二", "大三", "大四"],
        "是否使用AI": ["否", "是"],
        "专业": ["数学与应用数学", "统计学", "计算机科学", "教育技术"],
    },
    "analyses": [
        {"method": "descriptives", "numeric": NUMERIC, "categorical": CATEGORICAL},
        {"method": "reliability"},
        {"method": "kmo_bartlett", "items": ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7", "Q8"]},
        {"method": "normality", "variables": ["成绩", "满意度", "每周学习时长", "学习动机得分", "学习策略得分"]},
        {"method": "independent_t_test", "group": "性别", "outcome": "成绩",
         "rationale": "性别为二分类分组变量、成绩为连续变量，符合独立样本 t 检验条件。"},
        {"method": "paired_t_test", "var1": "前测成绩", "var2": "后测成绩",
         "rationale": "同一批学生前后两次测量，差值配对。"},
        {"method": "one_way_anova", "factor": "专业", "outcome": "满意度",
         "rationale": "专业为 4 分类变量、满意度为连续变量，比较 4 组均值。"},
        {"method": "mann_whitney", "group": "性别", "outcome": "满意度",
         "rationale": "满意度 Shapiro-Wilk 检验提示非正态，采用非参数替代方案。"},
        {"method": "kruskal_wallis", "factor": "年级", "outcome": "每周学习时长",
         "rationale": "每周学习时长呈明显右偏分布，采用 Kruskal-Wallis 非参数检验。"},
        {"method": "chi_square", "row": "年级", "column": "是否使用AI",
         "rationale": "两个分类变量的独立性检验。"},
        {"method": "correlation", "methods": ["pearson", "spearman"], "pairs": [
            ["成绩", "学习动机得分"],
            ["成绩", "学习策略得分"],
            ["成绩", "每周学习时长"],
            ["满意度", "成绩"],
            ["前测成绩", "后测成绩"],
        ]},
        {"method": "ols_simple", "dependent": "成绩", "predictors": ["学习动机得分"]},
        {"method": "ols_multiple", "dependent": "成绩",
         "predictors": ["学习动机得分", "学习策略得分", "每周学习时长", "性别"]},
    ],
}


def demo_options() -> dict[str, Any]:
    """返回深拷贝，避免调用方修改全局配置。"""
    import copy

    return copy.deepcopy(DEMO_OPTIONS)
