from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd

from analysis.stat_methods import independent_t_test, paired_t_test

G1 = [24, 26, 25, 27, 28, 30, 29, 26, 25, 27]
G2 = [20, 22, 21, 19, 23, 24, 20, 22, 21, 18]


def make_two_group_frame(g1, g2):
    return pd.DataFrame({"组别": ["A"] * len(g1) + ["B"] * len(g2), "得分": list(g1) + list(g2)})


class IndependentTTestTest(unittest.TestCase):
    def test_known_values(self):
        # 参考值来自 scipy.stats.ttest_ind 与 scipy.stats.levene(center="mean")
        result = independent_t_test(make_two_group_frame(G1, G2), {"group": "组别", "outcome": "得分"}, {})
        statistics = result["statistics"]
        self.assertAlmostEqual(statistics["student_t"], 6.861993625888843, places=9)
        self.assertAlmostEqual(statistics["student_p"], 2.0258455797048593e-06, places=14)
        self.assertEqual(statistics["student_df"], 18)
        self.assertAlmostEqual(statistics["levene"]["statistic"], 0.045, places=12)
        self.assertAlmostEqual(statistics["levene"]["p"], 0.8343876191078505, places=9)
        self.assertEqual(statistics["used"], "student")
        self.assertAlmostEqual(statistics["mean_difference"], 5.7, places=12)
        self.assertGreater(statistics["cohen_d"], 2.0)
        self.assertIn("显著", result["conclusion"])
        self.assertEqual(len(result["tables"]), 2)

    def test_welch_when_variances_unequal(self):
        narrow = [10, 10, 11, 10, 11, 10, 11, 10, 10, 11]
        wide = [1, 20, 2, 25, 3, 30, 4, 35, 5, 40]
        result = independent_t_test(make_two_group_frame(narrow, wide), {"group": "组别", "outcome": "得分"}, {})
        statistics = result["statistics"]
        self.assertLess(statistics["levene"]["p"], 0.05)
        self.assertEqual(statistics["used"], "welch")
        self.assertAlmostEqual(statistics["chosen_t"], statistics["welch_t"], places=12)
        self.assertAlmostEqual(statistics["chosen_p"], statistics["welch_p"], places=12)
        self.assertTrue(any("Welch" in warning for warning in result["warnings"]))

    def test_invalid_cases(self):
        frame = pd.DataFrame({"组别": ["A", "A", "B", "B"], "得分": [1, 2, 3, 4]})
        with self.assertRaises(ValueError):
            independent_t_test(frame, {"group": "组别"}, {})
        frame_three = pd.DataFrame({"组别": ["A", "A", "B", "B", "C", "C"], "得分": [1, 2, 3, 4, 5, 6]})
        with self.assertRaises(ValueError):
            independent_t_test(frame_three, {"group": "组别", "outcome": "得分"}, {})
        frame_text = pd.DataFrame({"组别": ["A", "A", "B", "B"], "得分": ["高", "低", "高", "低"]})
        with self.assertRaises(ValueError):
            independent_t_test(frame_text, {"group": "组别", "outcome": "得分"}, {})


class PairedTTestTest(unittest.TestCase):
    PRE = [65, 70, 68, 72, 75, 66, 71, 69]
    POST = [70, 74, 72, 78, 79, 70, 76, 73]

    def test_known_values(self):
        frame = pd.DataFrame({"前测": self.PRE, "后测": self.POST})
        result = paired_t_test(frame, {"var1": "前测", "var2": "后测"}, {})
        statistics = result["statistics"]
        self.assertAlmostEqual(statistics["t"], 16.837458240482736, places=9)
        self.assertAlmostEqual(statistics["p"], 6.380799701381439e-07, places=15)
        self.assertEqual(statistics["df"], 7)
        self.assertAlmostEqual(statistics["mean_difference"], 4.5, places=12)
        self.assertIn("显著", result["conclusion"])

    def test_smaller_improvement_not_significant(self):
        frame = pd.DataFrame({"前测": [10, 12, 11, 13, 15, 14], "后测": [10.5, 11.5, 12.0, 13.2, 14.1, 14.5]})
        result = paired_t_test(frame, {"var1": "前测", "var2": "后测"}, {})
        self.assertGreater(result["statistics"]["p"], 0.05)
        self.assertIn("未发现", result["conclusion"])

    def test_missing_arguments(self):
        with self.assertRaises(ValueError):
            paired_t_test(pd.DataFrame({"a": [1, 2, 3]}), {"var1": "a"}, {})


if __name__ == "__main__":
    unittest.main()
