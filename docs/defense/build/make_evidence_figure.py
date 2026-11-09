from __future__ import annotations

import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.ticker import FuncFormatter

OUT = r"D:\Codex\Projects\MathHub\docs\defense"
FONT = r"C:\Windows\Fonts\msyh.ttc"
fm.fontManager.addfont(FONT)
CN = fm.FontProperties(fname=FONT).get_name()
plt.rcParams.update({
    "font.family": CN,
    "font.size": 9,
    "axes.titlesize": 11,
    "axes.labelsize": 9,
    "axes.edgecolor": "#c9cedc",
    "axes.linewidth": 0.8,
    "xtick.color": "#6b7280",
    "ytick.color": "#6b7280",
    "text.color": "#1f2a44",
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
})

NAVY = "#1f2a44"
VIOLET = "#6d64c8"
BLUE = "#4976ef"
MINT = "#2f7d4f"
MUTED = "#6b7280"
LINE = "#e6e9f2"

fig, axes = plt.subplots(1, 2, figsize=(11.2, 4.0), gridspec_kw={"width_ratios": [1.25, 1.0]})
fig.subplots_adjust(left=0.085, right=0.97, top=0.82, bottom=0.19, wspace=0.42)

# Panel A: p95 latency
ax = axes[0]
labels = ["静态 index", "/me", "/courses", "/health", "/graph"]
values = [15.7, 16.5, 17.0, 19.9, 26.5]
colors = [BLUE, BLUE, BLUE, VIOLET, VIOLET]
y = list(range(len(labels)))
bars = ax.barh(y, values, height=0.58, color=colors, edgecolor="white", linewidth=1.2)
ax.set_yticks(y)
ax.set_yticklabels(labels, fontsize=9)
ax.invert_yaxis()
ax.set_xlim(0, 32)
ax.set_xlabel("p95 响应时间（ms）")
ax.set_title("(A) 业务接口 p95 基线", loc="left", color=NAVY, pad=10, fontweight="bold")
for bar, value in zip(bars, values):
    ax.text(value + 0.7, bar.get_y() + bar.get_height() / 2, f"{value:g}", va="center", ha="left", fontsize=8.5, color=NAVY)
ax.text(0.99, 0.96, "目标 < 1500 ms", transform=ax.transAxes, ha="right", va="top", fontsize=8, color=MUTED)
ax.grid(axis="x", color=LINE, linewidth=0.7)
ax.set_axisbelow(True)
for spine in ("top", "right", "left"):
    ax.spines[spine].set_visible(False)
ax.tick_params(axis="y", length=0)

# Panel B: tests
ax = axes[1]
labels_b = ["后端\n(Maven)", "前端\n(Vitest)", "E2E\n(Playwright)"]
values_b = [151, 42, 27]
colors_b = [NAVY, VIOLET, MINT]
x = list(range(len(labels_b)))
bars_b = ax.bar(x, values_b, width=0.55, color=colors_b, edgecolor="white", linewidth=1.2)
ax.set_xticks(x)
ax.set_xticklabels(labels_b, fontsize=9)
ax.set_ylim(0, 175)
ax.set_ylabel("通过用例数")
ax.set_title("(B) 自动化回归", loc="left", color=NAVY, pad=10, fontweight="bold")
for bar, value in zip(bars_b, values_b):
    ax.text(bar.get_x() + bar.get_width() / 2, value + 5, str(value), ha="center", va="bottom", fontsize=10, fontweight="bold", color=NAVY)
ax.text(0.98, 0.92, "CI: backend + frontend build", transform=ax.transAxes, ha="right", va="top", fontsize=8, color=MUTED)
ax.grid(axis="y", color=LINE, linewidth=0.7)
ax.set_axisbelow(True)
for spine in ("top", "right"):
    ax.spines[spine].set_visible(False)
ax.tick_params(axis="x", length=0)

fig.text(0.085, 0.955, "MathHub 工程证据", fontsize=15, fontweight="bold", color=NAVY)
fig.text(0.085, 0.905, "单机基线 · 2026-11-09 · 首屏 LCP 412–432 ms · 并发生成不计入模型耗时", fontsize=8.5, color=MUTED)
fig.text(0.085, 0.035, "来源：docs/Acceptance-Checklist.md 第 3/9/13 节；完整命令见附录 A。", fontsize=7.5, color=MUTED)

path = os.path.join(OUT, "mathhub-evidence.png")
fig.savefig(path, dpi=240, bbox_inches="tight")
print("figure written:", path)
