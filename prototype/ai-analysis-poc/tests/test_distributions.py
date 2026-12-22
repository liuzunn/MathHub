from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from analysis import distributions as d


class NormalDistributionTest(unittest.TestCase):
    def test_norm_cdf_and_sf(self):
        self.assertAlmostEqual(d.norm_cdf(0.0), 0.5, places=15)
        self.assertAlmostEqual(d.norm_cdf(1.959963984540054), 0.975, places=12)
        self.assertAlmostEqual(d.norm_sf(1.959963984540054), 0.025, places=12)
        self.assertAlmostEqual(d.norm_sf(1.96), 0.024997895148220435, places=14)

    def test_norm_ppf_known_values(self):
        self.assertAlmostEqual(d.norm_ppf(0.975), 1.959963984540054, places=12)
        self.assertAlmostEqual(d.norm_ppf(0.5), 0.0, places=14)
        self.assertAlmostEqual(d.norm_ppf(0.001), -3.090232306167813, places=10)
        self.assertEqual(d.norm_ppf(0.0), float("-inf"))
        self.assertEqual(d.norm_ppf(1.0), float("inf"))

    def test_norm_ppf_cdf_roundtrip(self):
        for probability in (1e-6, 0.01, 0.2, 0.5, 0.8, 0.975, 1 - 1e-6):
            value = d.norm_ppf(probability)
            self.assertAlmostEqual(d.norm_cdf(value), probability, places=11)


class TDistributionTest(unittest.TestCase):
    def test_t_critical_value(self):
        # t(0.975, 10) = 2.2281388519862744；双侧 p = 0.05
        self.assertAlmostEqual(d.t_ppf(0.975, 10), 2.2281388519862744, places=10)
        self.assertAlmostEqual(d.t_sf_two_sided(2.2281388519862744, 10), 0.05, places=9)

    def test_t_upper_tail_matches_lower_tail(self):
        for t_value, df in ((0.5, 5), (2.0, 30), (6.0, 3)):
            self.assertAlmostEqual(d.t_sf(t_value, df), 1 - d.t_cdf(t_value, df), places=12)
            self.assertAlmostEqual(d.t_sf_two_sided(t_value, df), 2 * d.t_sf(abs(t_value), df), places=12)

    def test_t_invalid_df(self):
        with self.assertRaises(ValueError):
            d.t_sf_two_sided(1.0, 0)


class FAndChiSquareTest(unittest.TestCase):
    def test_f_critical_value(self):
        # F(0.95; 1, 10) = 4.9646
        self.assertAlmostEqual(d.f_sf(4.9646, 1, 10), 0.05, delta=1e-6)

    def test_chi_square_critical_values(self):
        # 卡方分布 0.95 分位数：df=1 -> 3.841458821，df=5 -> 11.0705
        self.assertAlmostEqual(d.chi2_sf(3.841458821, 1), 0.05, delta=1e-8)
        self.assertAlmostEqual(d.chi2_sf(11.0705, 5), 0.05, delta=1e-6)
        self.assertAlmostEqual(d.chi2_sf(2.0, 2), math.exp(-1.0), places=14)

    def test_chi2_ppf(self):
        self.assertAlmostEqual(d.chi2_ppf(0.95, 1), 3.841458820694124, places=7)
        self.assertAlmostEqual(d.chi2_ppf(0.95, 5), 11.070497693516351, places=6)

    def test_f_and_t_relationship(self):
        for t_value in (0.5, 1.5, 3.0, 5.0):
            for df in (5, 20, 100):
                self.assertAlmostEqual(
                    d.f_sf(t_value * t_value, 1, df),
                    d.t_sf_two_sided(t_value, df),
                    places=12,
                )


class IncompleteFunctionsTest(unittest.TestCase):
    def test_betai_closed_form(self):
        # I_0.4(2, 3) = 1 - [(1-x)^4 + 4x(1-x)^3] = 0.5248
        self.assertAlmostEqual(d.betai(2, 3, 0.4), 0.5248, places=12)
        self.assertEqual(d.betai(2, 3, 0.0), 0.0)
        self.assertEqual(d.betai(2, 3, 1.0), 1.0)

    def test_gammainc_closed_form(self):
        self.assertAlmostEqual(d.gammainc(1.0, 2.5), 1 - math.exp(-2.5), places=13)
        self.assertAlmostEqual(d.gammaincc(1.0, 2.5), math.exp(-2.5), places=13)
        self.assertAlmostEqual(d.gammainc(0.5, 1.0) + d.gammaincc(0.5, 1.0), 1.0, places=14)

    def test_invalid_arguments(self):
        with self.assertRaises(ValueError):
            d.betai(0.0, 1.0, 0.5)
        with self.assertRaises(ValueError):
            d.gammainc(0.0, 1.0)
        with self.assertRaises(ValueError):
            d.chi2_sf(1.0, 0)


class ShapiroWilkTest(unittest.TestCase):
    DATA20 = [12.1, 11.8, 12.5, 13.0, 11.9, 12.2, 12.7, 11.5, 12.9, 12.0,
              12.4, 11.7, 12.3, 12.6, 11.6, 12.8, 12.1, 11.4, 13.1, 12.2]
    DATA5 = [1.2, 1.5, 1.9, 2.0, 2.4]
    DATA10 = [2.1, 2.4, 2.2, 2.8, 2.5, 1.9, 2.6, 2.3, 2.7, 2.0]
    DATA100 = [50.0 + 10 * (((i * 37) % 100) / 100.0) for i in range(100)]

    def test_reference_normal_data(self):
        # 参考值由 scipy.stats.shapiro 计算（数据固定，可离线复现）
        w, p = d.shapiro_wilk(self.DATA20)
        self.assertAlmostEqual(w, 0.9715153404043917, places=10)
        self.assertAlmostEqual(p, 0.7865089737567288, places=9)

    def test_reference_small_samples(self):
        w5, p5 = d.shapiro_wilk(self.DATA5)
        self.assertAlmostEqual(w5, 0.9804392640255247, places=10)
        self.assertAlmostEqual(p5, 0.9369553281396377, places=9)
        w10, p10 = d.shapiro_wilk(self.DATA10)
        self.assertAlmostEqual(w10, 0.9701646112306659, places=10)
        self.assertAlmostEqual(p10, 0.8923673075239228, places=9)

    def test_reference_non_normal_data(self):
        w, p = d.shapiro_wilk(self.DATA100)
        self.assertAlmostEqual(w, 0.9547247449917187, places=10)
        self.assertAlmostEqual(p, 0.0017217222029887408, places=8)

    def test_sample_size_limits(self):
        with self.assertRaises(ValueError):
            d.shapiro_wilk([1.0, 2.0])
        with self.assertRaises(ValueError):
            d.shapiro_wilk([1.0] * 10)

    def test_shapiro_symmetry(self):
        # 数据整体加常数或乘正常数不改变 W（尺度/位置不变性）
        w1, p1 = d.shapiro_wilk(self.DATA20)
        w2, p2 = d.shapiro_wilk([value * 3 + 10 for value in self.DATA20])
        self.assertAlmostEqual(w1, w2, places=10)
        self.assertAlmostEqual(p1, p2, places=8)


if __name__ == "__main__":
    unittest.main()
