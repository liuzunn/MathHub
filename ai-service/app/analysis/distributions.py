"""纯 Python 统计分布函数（无 scipy 依赖）。

实现内容
--------
* 标准正态分布：CDF / SF / PPF（Acklam 近似 + Halley 精化）
* 正则化不完全贝塔函数 I_x(a, b) 与不完全伽马函数 P/Q
* t 分布、F 分布、卡方分布的生存函数与分位数
* Shapiro-Wilk 正态性检验（Royston AS R94 / AS 181 算法，3 <= n <= 5000）

所有函数均为确定性数值实现，不依赖 scipy / statsmodels。
数值精度以正则化不完全函数级数/连分式为基础，可达 1e-12 量级；
单元测试使用已知临界值与 scipy 参考值校验。
"""
from __future__ import annotations

import math
from typing import Sequence

__all__ = [
    "norm_cdf", "norm_sf", "norm_ppf", "norm_pdf",
    "betai", "gammainc", "gammaincc",
    "t_sf", "t_sf_two_sided", "t_ppf", "t_cdf",
    "f_sf", "chi2_sf", "chi2_ppf", "shapiro_wilk",
]

_EPS = 1e-15
_FPMIN = 1e-300


def norm_pdf(x: float) -> float:
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


def norm_cdf(x: float) -> float:
    """标准正态分布下侧概率；x 为 -inf / inf 时返回 0 / 1。"""
    if math.isnan(x):
        return float("nan")
    if x == float("-inf"):
        return 0.0
    if x == float("inf"):
        return 1.0
    return 0.5 * math.erfc(-x / math.sqrt(2.0))


def norm_sf(x: float) -> float:
    """标准正态分布上侧概率（大 |x| 时比 1-CDF 更精确）。"""
    if math.isnan(x):
        return float("nan")
    if x == float("inf"):
        return 0.0
    if x == float("-inf"):
        return 1.0
    return 0.5 * math.erfc(x / math.sqrt(2.0))


# Acklam 逆正态近似系数
_A = (-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
      1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00)
_B = (-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
      6.680131188771972e+01, -1.328068155288572e+01)
_C = (-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
      -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00)
_D = (7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
      3.754408661907416e+00)
_P_LOW = 0.02425


def norm_ppf(p: float) -> float:
    """标准正态分位数；p 在 (0,1) 内，边界返回 +/-inf。"""
    if p <= 0.0:
        return float("-inf") if p == 0.0 else float("nan")
    if p >= 1.0:
        return float("inf") if p == 1.0 else float("nan")
    if p < _P_LOW:
        q = math.sqrt(-2.0 * math.log(p))
        x = (((((_C[0] * q + _C[1]) * q + _C[2]) * q + _C[3]) * q + _C[4]) * q + _C[5]) / \
            ((((_D[0] * q + _D[1]) * q + _D[2]) * q + _D[3]) * q + 1.0)
    elif p <= 1.0 - _P_LOW:
        q = p - 0.5
        r = q * q
        x = (((((_A[0] * r + _A[1]) * r + _A[2]) * r + _A[3]) * r + _A[4]) * r + _A[5]) * q / \
            (((((_B[0] * r + _B[1]) * r + _B[2]) * r + _B[3]) * r + _B[4]) * r + 1.0)
    else:
        q = math.sqrt(-2.0 * math.log(1.0 - p))
        x = -(((((_C[0] * q + _C[1]) * q + _C[2]) * q + _C[3]) * q + _C[4]) * q + _C[5]) / \
            ((((_D[0] * q + _D[1]) * q + _D[2]) * q + _D[3]) * q + 1.0)
    # Halley 精化，达到机器精度
    for _ in range(2):
        e = norm_cdf(x) - p
        u = e * math.sqrt(2.0 * math.pi) * math.exp(0.5 * x * x)
        x = x - u / (1.0 + 0.5 * x * u)
    return x


def _betacf(a: float, b: float, x: float) -> float:
    """不完全贝塔连分式（Lentz 法），与 Numerical Recipes 一致。"""
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < _FPMIN:
        d = _FPMIN
    d = 1.0 / d
    h = d
    for m in range(1, 10001):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = 1.0 + aa / c
        if abs(c) < _FPMIN:
            c = _FPMIN
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = 1.0 + aa / c
        if abs(c) < _FPMIN:
            c = _FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-16:
            return h
    raise ArithmeticError("不完全贝塔连分式未收敛")


def betai(a: float, b: float, x: float) -> float:
    """正则化不完全贝塔函数 I_x(a, b)。"""
    if not (a > 0.0 and b > 0.0):
        raise ValueError("betai 要求 a, b > 0")
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    ln_bt = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + \
        a * math.log(x) + b * math.log1p(-x)
    bt = math.exp(ln_bt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def _gser(a: float, x: float) -> float:
    """下侧正则化不完全伽马 P(a, x)，级数法（x < a+1）。"""
    if x <= 0.0:
        return 0.0
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(100000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-16:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gcf(a: float, x: float) -> float:
    """上侧正则化不完全伽马 Q(a, x)，连分式法（x >= a+1）。"""
    if x <= 0.0:
        return 1.0
    b = x + 1.0 - a
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, 100000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = b + an / c
        if abs(c) < _FPMIN:
            c = _FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-16:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def gammainc(a: float, x: float) -> float:
    """正则化下侧不完全伽马 P(a, x) = gamma(a, x) / Gamma(a)。"""
    if a <= 0.0:
        raise ValueError("gammainc 要求 a > 0")
    if x < 0.0:
        raise ValueError("gammainc 要求 x >= 0")
    if x == 0.0:
        return 0.0
    if x < a + 1.0:
        return _gser(a, x)
    return 1.0 - _gcf(a, x)


def gammaincc(a: float, x: float) -> float:
    """正则化上侧不完全伽马 Q(a, x) = 1 - P(a, x)。"""
    if a <= 0.0:
        raise ValueError("gammaincc 要求 a > 0")
    if x < 0.0:
        raise ValueError("gammaincc 要求 x >= 0")
    if x == 0.0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gser(a, x)
    return _gcf(a, x)


def t_cdf(t: float, df: float) -> float:
    """t 分布下侧概率。"""
    if df <= 0:
        raise ValueError("t_cdf 要求 df > 0")
    if t == float("inf"):
        return 1.0
    if t == float("-inf"):
        return 0.0
    tail = 0.5 * betai(0.5 * df, 0.5, df / (df + t * t))
    return 1.0 - tail if t >= 0 else tail


def t_sf(t: float, df: float) -> float:
    """t 分布上侧概率 P(T > t)（上侧直接计算，避免相减抵消）。"""
    if df <= 0:
        raise ValueError("t_sf 要求 df > 0")
    if t == float("inf"):
        return 0.0
    if t == float("-inf"):
        return 1.0
    tail = 0.5 * betai(0.5 * df, 0.5, df / (df + t * t))
    if t > 0:
        return tail
    if t < 0:
        return 1.0 - tail
    return 0.5


def t_sf_two_sided(t: float, df: float) -> float:
    """t 检验双侧 p 值 P(|T| > |t|)。"""
    if df <= 0:
        raise ValueError("t_sf_two_sided 要求 df > 0")
    if t == 0.0:
        return 1.0
    return betai(0.5 * df, 0.5, df / (df + t * t))


def t_ppf(p: float, df: float) -> float:
    """t 分布分位数（二分法，精度 1e-12）。"""
    if not 0.0 < p < 1.0:
        if p == 0.0:
            return float("-inf")
        if p == 1.0:
            return float("inf")
        raise ValueError("t_ppf 要求 0 < p < 1")
    if p == 0.5:
        return 0.0
    if p < 0.5:
        return -t_ppf(1.0 - p, df)
    lo, hi = 0.0, 1.0
    while t_cdf(hi, df) < p:
        hi *= 2.0
        if hi > 1e15:
            return float("inf")
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if t_cdf(mid, df) < p:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-12 * max(1.0, abs(hi)):
            break
    return 0.5 * (lo + hi)


def f_sf(f: float, df1: float, df2: float) -> float:
    """F 分布上侧概率 P(F > f)。"""
    if df1 <= 0 or df2 <= 0:
        raise ValueError("f_sf 要求 df1, df2 > 0")
    if f <= 0:
        return 1.0
    if f == float("inf"):
        return 0.0
    return betai(0.5 * df2, 0.5 * df1, df2 / (df2 + df1 * f))


def chi2_sf(x: float, df: float) -> float:
    """卡方分布上侧概率 P(X > x)。"""
    if df <= 0:
        raise ValueError("chi2_sf 要求 df > 0")
    if x <= 0:
        return 1.0
    return gammaincc(0.5 * df, 0.5 * x)


def chi2_ppf(p: float, df: float) -> float:
    """卡方分布分位数（二分法）。"""
    if not 0.0 < p < 1.0:
        raise ValueError("chi2_ppf 要求 0 < p < 1")
    lo, hi = 0.0, max(1.0, df)
    while 1.0 - chi2_sf(hi, df) < p:
        hi *= 2.0
        if hi > 1e15:
            raise ValueError("chi2_ppf 未收敛")
    for _ in range(500):
        mid = 0.5 * (lo + hi)
        if 1.0 - chi2_sf(mid, df) < p:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-12 * max(1.0, abs(hi)):
            break
    return 0.5 * (lo + hi)


def _poly(cc: Sequence[float], x: float) -> float:
    """计算 cc[0] + x*(cc[1] + x*(...))，对应 AS 181.2 的 poly。"""
    ret = cc[0]
    if len(cc) > 1:
        p = x * cc[-1]
        for j in range(len(cc) - 2, 0, -1):
            p = (p + cc[j]) * x
        ret += p
    return ret


def _sign(x: int) -> float:
    return 1.0 if x > 0 else (-1.0 if x < 0 else 0.0)


def shapiro_wilk(values: Sequence[float]) -> tuple[float, float]:
    """Shapiro-Wilk 正态性检验（Royston AS R94）。

    返回 (W, p)。算法与 R 的 shapiro.test / scipy.stats.shapiro 一致，
    适用于 3 <= n <= 5000；n 超出范围抛 ValueError。
    """
    x = sorted(float(v) for v in values)
    n = len(x)
    if n < 3:
        raise ValueError("Shapiro-Wilk 需要至少 3 个观测")
    if n > 5000:
        raise ValueError("Shapiro-Wilk 仅支持 n <= 5000")
    nn2 = n // 2
    small = 1e-19
    g = (-2.273, 0.459)
    c1 = (0.0, 0.221157, -0.147981, -2.07119, 4.434685, -2.706056)
    c2 = (0.0, 0.042981, -0.293762, -1.752461, 5.682633, -3.582633)
    c3 = (0.544, -0.39978, 0.025054, -6.714e-4)
    c4 = (1.3822, -0.77857, 0.062767, -0.0020322)
    c5 = (-1.5861, -0.31082, -0.083751, 0.0038915)
    c6 = (-0.4803, -0.082676, 0.0030302)

    a = [0.0] * (nn2 + 1)  # 1-based
    an = float(n)
    if n == 3:
        a[1] = 0.70710678
    else:
        an25 = an + 0.25
        summ2 = 0.0
        for i in range(1, nn2 + 1):
            a[i] = norm_ppf((i - 0.375) / an25)
            summ2 += a[i] * a[i]
        summ2 *= 2.0
        ssumm2 = math.sqrt(summ2)
        rsn = 1.0 / math.sqrt(an)
        a1 = _poly(c1, rsn) - a[1] / ssumm2
        if n > 5:
            i1 = 3
            a2 = -a[2] / ssumm2 + _poly(c2, rsn)
            fac = math.sqrt((summ2 - 2.0 * a[1] ** 2 - 2.0 * a[2] ** 2) /
                            (1.0 - 2.0 * a1 ** 2 - 2.0 * a2 ** 2))
            a[2] = a2
        else:
            i1 = 2
            fac = math.sqrt((summ2 - 2.0 * a[1] ** 2) / (1.0 - 2.0 * a1 ** 2))
        a[1] = a1
        for i in range(i1, nn2 + 1):
            a[i] /= -fac

    rng = x[-1] - x[0]
    if rng < small:
        raise ValueError("Shapiro-Wilk 无法检验：数据取值范围为零")

    # 按照 AS R94 的符号组合计算协方差
    xx = x[0] / rng
    sx = xx
    sa = -a[1]
    i = 1
    j = n - 1
    while i < n:
        xi = x[i] / rng
        sx += xi
        i += 1
        if i != j:
            sa += _sign(i - j) * a[min(i, j)]
        xx = xi
        j -= 1
    sa /= n
    sx /= n
    ssa = ssx = sax = 0.0
    i, j = 0, n - 1
    while i < n:
        asa = (_sign(i - j) * a[min(i, j) + 1] - sa) if i != j else -sa
        xsx = x[i] / rng - sx
        ssa += asa * asa
        ssx += xsx * xsx
        sax += asa * xsx
        i += 1
        j -= 1
    ssassx = math.sqrt(ssa * ssx)
    w1 = (ssassx - sax) * (ssassx + sax) / (ssa * ssx)
    w = 1.0 - w1

    if n == 3:
        pi6 = 1.90985931710274
        stqr = 1.04719755119660
        p = pi6 * (math.asin(math.sqrt(w)) - stqr)
        return w, max(p, 0.0)

    y = math.log(w1)
    xx = math.log(an)
    if n <= 11:
        gamma = _poly(g, an)
        if y >= gamma:
            return w, 1e-99
        y = -math.log(gamma - y)
        m = _poly(c3, an)
        s = math.exp(_poly(c4, an))
    else:
        m = _poly(c5, xx)
        s = math.exp(_poly(c6, xx))
    p = norm_sf((y - m) / s)  # 上侧概率
    return w, p
