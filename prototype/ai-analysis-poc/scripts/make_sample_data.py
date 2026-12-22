"""生成演示用问卷数据 data/sample_questionnaire.csv。

固定随机种子，输出可复现；构造了适度效应，使演示中的主要检验显著：
* 性别 -> 成绩 / 满意度
* 专业 -> 满意度
* 年级 -> 每周学习时长（非正态）/ 是否使用 AI（卡方关联）
* 前测 -> 后测（配对提升）
* 学习动机、学习策略 -> 成绩（相关 / 回归）

用法：python scripts/make_sample_data.py
"""
from __future__ import annotations

import csv
import math
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "sample_questionnaire.csv"

GRADES = ["大一", "大二", "大三", "大四"]
MAJORS = ["数学与应用数学", "统计学", "计算机科学", "教育技术"]
MAJOR_EFFECT_GRADE = {"数学与应用数学": 2.0, "统计学": -1.0, "计算机科学": 3.0, "教育技术": -2.5}
MAJOR_EFFECT_SAT = {"数学与应用数学": 0.5, "统计学": -0.5, "计算机科学": 0.9, "教育技术": -0.8}
SUGGESTIONS = [
    "希望增加案例驱动的课堂练习",
    "建议提供更多课后答疑时间",
    "课程节奏偏快，希望有回放",
    "小组作业分工可以更明确",
    "希望增加与专业结合的实践项目",
    "推荐补充数据可视化相关工具教学",
    "课堂互动很好，希望继续保持",
    "希望期末复习资料更系统一些",
    "希望增加编程实操环节",
    "建议引入更多真实数据集",
    "希望作业反馈更及时",
    "课程内容充实，收获很大",
    "希望增加跨学科案例分析",
    "建议提前公布考核标准",
    "希望有更多自主选题空间",
]


def clip(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def main() -> None:
    rng = random.Random(20241130)
    rows = []
    sid = 0
    cells = [(grade, major) for grade in GRADES for major in MAJORS for _ in range(11)]
    rng.shuffle(cells)
    for grade, major in cells:
        sid += 1
        gi = GRADES.index(grade)
        female = rng.random() < 0.55
        gender = "女" if female else "男"
        # 潜在特质：动机 / 策略（相关）
        motivation = rng.gauss(3.45 + (0.12 if female else 0.0), 0.72)
        strategy = 3.25 + 0.48 * (motivation - 3.45) + rng.gauss(0.0, 0.63)
        items = []
        for base in (motivation, motivation, motivation, motivation,
                     strategy, strategy, strategy, strategy):
            items.append(int(clip(round(base + rng.gauss(0, 0.62)), 1, 5)))
        mot_score = round(sum(items[:4]) / 4, 2)
        strat_score = round(sum(items[4:]) / 4, 2)
        weekly = round(math.exp(1.85 + 0.28 * gi + rng.gauss(0, 0.42)), 1)
        pre = round(clip(62 + 5.2 * motivation + 2.0 * (gi - 1.5) + rng.gauss(0, 6.0), 20, 100), 1)
        post = round(clip(pre + 5.5 + rng.gauss(0, 7.0), 20, 100), 1)
        grade_score = clip(
            45 + 5.0 * motivation + 4.2 * strategy + 0.55 * (weekly - 10.0)
            + (4.2 if female else 0.0) + MAJOR_EFFECT_GRADE[major] + rng.gauss(0, 4.8),
            25, 100,
        )
        satisfaction = round(clip(
            3.8 + 0.62 * motivation + 0.3 * strategy + MAJOR_EFFECT_SAT[major]
            + (0.7 if female else 0.0) + rng.gauss(0, 1.2),
            1, 10,
        ), 1)
        use_ai_prob = sigmoid(-1.4 + 1.15 * gi + (0.25 if major == "计算机科学" else 0.0))
        use_ai = "是" if rng.random() < use_ai_prob else "否"
        suggestion = rng.choice(SUGGESTIONS) if rng.random() < 0.16 else ""
        rows.append({
            "编号": f"S{sid:04d}",
            "性别": gender,
            "年级": grade,
            "专业": major,
            "Q1": items[0], "Q2": items[1], "Q3": items[2], "Q4": items[3],
            "Q5": items[4], "Q6": items[5], "Q7": items[6], "Q8": items[7],
            "学习动机得分": mot_score,
            "学习策略得分": strat_score,
            "每周学习时长": weekly,
            "前测成绩": pre,
            "后测成绩": post,
            "成绩": round(grade_score, 1),
            "满意度": satisfaction,
            "是否使用AI": use_ai,
            "建议": suggestion,
        })

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {OUT} rows={len(rows)} cols={len(rows[0])}")


if __name__ == "__main__":
    main()
