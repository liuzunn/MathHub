"""开发期交叉校验：仅在装有 scipy 的环境运行，不属于交付依赖。

用法：python scripts/validate_against_scipy.py
"""
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analysis import distributions as d  # noqa: E402

try:
    from scipy import special, stats  # noqa: WPS433
except Exception as exc:  # pragma: no cover
    print("scipy 不可用，跳过:", exc)
    raise SystemExit(0)


def rel(a, b):
    if b == 0:
        return abs(a)
    return abs(a - b) / abs(b)


worst = {"norm_ppf": 0, "t": 0, "f": 0, "chi2": 0, "beta": 0, "gamma": 0, "sw_w": 0, "sw_p": 0}

for p in [1e-9, 1e-6, 1e-4, 0.001, 0.01, 0.025, 0.1, 0.3, 0.5, 0.7, 0.9, 0.975, 0.999, 1 - 1e-9]:
    x = d.norm_ppf(p)
    ref = stats.norm.ppf(p)
    worst["norm_ppf"] = max(worst["norm_ppf"], rel(x, ref))

for df in [1, 2, 3, 5, 10, 30, 100, 1000]:
    for t in [-10, -3.5, -1, 0, 0.5, 1.96, 2.5, 5, 20]:
        ref = 2 * stats.t.sf(abs(t), df)
        worst["t"] = max(worst["t"], rel(d.t_sf_two_sided(t, df), ref))
        ref1 = stats.t.sf(t, df)
        worst["t"] = max(worst["t"], rel(d.t_sf(t, df), ref1))
    for p in [0.01, 0.05, 0.5, 0.95, 0.99]:
        worst["t"] = max(worst["t"], rel(d.t_ppf(p, df), stats.t.ppf(p, df)))

for df1, df2 in [(1, 1), (2, 10), (3, 30), (5, 100), (10, 5), (30, 500)]:
    for f in [0.01, 0.5, 1, 2, 4.5, 10, 50]:
        worst["f"] = max(worst["f"], rel(d.f_sf(f, df1, df2), stats.f.sf(f, df1, df2)))

for df in [1, 2, 5, 10, 30, 100, 500]:
    for x in [0.01, 0.5, 1, 3.841, 10, 50, 200]:
        worst["chi2"] = max(worst["chi2"], rel(d.chi2_sf(x, df), stats.chi2.sf(x, df)))
    for p in [0.01, 0.5, 0.95, 0.99]:
        worst["chi2"] = max(worst["chi2"], rel(d.chi2_ppf(p, df), stats.chi2.ppf(p, df)))

for a, b in [(0.5, 0.5), (1, 1), (2.5, 7.5), (10, 0.5), (30, 40)]:
    for x in [1e-6, 0.01, 0.2, 0.5, 0.8, 0.99, 1 - 1e-6]:
        worst["beta"] = max(worst["beta"], rel(d.betai(a, b, x), special.betainc(a, b, x)))

for a in [0.5, 1, 2.5, 10, 100]:
    for x in [1e-6, 0.01, 0.5, 2, 10, 50, 200]:
        worst["gamma"] = max(worst["gamma"], rel(d.gammainc(a, x), special.gammainc(a, x)))
        worst["gamma"] = max(worst["gamma"], rel(d.gammaincc(a, x), special.gammaincc(a, x)))

random.seed(20241130)
for n in [3, 4, 5, 6, 8, 10, 11, 12, 15, 20, 50, 120, 500, 2000, 5000]:
    for kind in ("normal", "lognormal", "uniform"):
        if kind == "normal":
            data = [random.gauss(10, 3) for _ in range(n)]
        elif kind == "lognormal":
            data = [math.exp(random.gauss(0, 0.7)) for _ in range(n)]
        else:
            data = [random.uniform(-1, 1) for _ in range(n)]
        w, p = d.shapiro_wilk(data)
        ref_w, ref_p = stats.shapiro(data)
        worst["sw_w"] = max(worst["sw_w"], abs(w - ref_w))
        worst["sw_p"] = max(worst["sw_p"], abs(min(max(p, 0), 1) - ref_p))

for key, value in worst.items():
    print(f"{key:10s} {value:.3e}")
failed = [k for k, v in worst.items() if v > 1e-6]
print("FAILED:" if failed else "ALL MATCH scipy (tolerance 1e-6):", failed)
