from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd

from analysis.stat_methods import kruskal_wallis, mann_whitney


class MannWhitneyTest(unittest.TestCase):
    def test_known_values(self):
        x1 = [7, 8, 6, 9, 10]
        x2 = [4, 5, 3, 6, 2]
        frame = pd.DataFrame({"组别": ["A"] * 5 + ["B"] * 5, "得分": x1 + x2})
        result = mann_whitney(frame, {"group": "组别", "outcome": "得分"}, {})
        statistics = result["statistics"]
        # scipy.stats.mannwhitneyu 的 p=0.015970696353780123；本实现报告 min(U1,U2)=0.5
        self.assertAlmostEqual(statistics["p"], 0.015970696353780123, places=12)
        self.assertAlmostEqual(statistics["U1"], 24.5, places=10)
        self.assertAlmostEqual(statistics["U2"], 0.5, places=10)
        self.assertAlmostEqual(statistics["U"], 0.5, places=10)
        self.assertAlmostEqual(statistics["U1"] + statistics["U2"], 25.0, places=10)
        self.assertAlmostEqual(statistics["effect_r"], 2.4095845204050446 / (10 ** 0.5), places=10)
        self.assertIn("显著", result["conclusion"])

    def test_ties_and_no_significance(self):
        x1 = [1, 2, 3, 4, 5]
        x2 = [1, 2, 3, 4, 5]
        frame = pd.DataFrame({"组别": ["A"] * 5 + ["B"] * 5, "得分": x1 + x2})
        result = mann_whitney(frame, {"group": "组别", "outcome": "得分"}, {})
        self.assertAlmostEqual(result["statistics"]["p"], 1.0, places=10)
        self.assertIn("未发现", result["conclusion"])

    def test_invalid_group_count(self):
        frame = pd.DataFrame({"组别": ["A", "B", "C"], "得分": [1, 2, 3]})
        with self.assertRaises(ValueError):
            mann_whitney(frame, {"group": "组别", "outcome": "得分"}, {})


class KruskalWallisTest(unittest.TestCase):
    def test_known_values(self):
        groups = {
            "A": [1, 2, 3, 4, 9, 10],
            "B": [2, 3, 4, 5, 6, 7, 8],
            "C": [7, 8, 9, 10, 11, 12],
        }
        rows = [{"组别": label, "得分": value} for label, values in groups.items() for value in values]
        result = kruskal_wallis(pd.DataFrame(rows), {"factor": "组别", "outcome": "得分"}, {})
        statistics = result["statistics"]
        # scipy.stats.kruskal: H=7.438343210187884, p=0.024254051458640884
        self.assertAlmostEqual(statistics["H_corrected"], 7.438343210187884, places=9)
        self.assertAlmostEqual(statistics["p"], 0.024254051458640884, places=12)
        self.assertEqual(statistics["df"], 2)
        self.assertIn("显著", result["conclusion"])

    def test_tie_correction_applied(self):
        groups = {
            "A": [1, 1, 2, 2, 3, 3],
            "B": [2, 2, 3, 3, 4, 4],
            "C": [3, 3, 4, 4, 5, 5],
        }
        rows = [{"组别": label, "得分": value} for label, values in groups.items() for value in values]
        result = kruskal_wallis(pd.DataFrame(rows), {"factor": "组别", "outcome": "得分"}, {})
        statistics = result["statistics"]
        self.assertLess(statistics["tie_correction"], 1.0)
        self.assertNotAlmostEqual(statistics["H"], statistics["H_corrected"], places=8)
        self.assertTrue(0.0 <= statistics["p"] <= 1.0)


if __name__ == "__main__":
    unittest.main()
