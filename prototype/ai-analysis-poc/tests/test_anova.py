from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd

from analysis.stat_methods import one_way_anova

GROUPS = {
    "A": [85, 82, 88, 90, 86],
    "B": [78, 80, 76, 79, 82],
    "C": [92, 95, 90, 93, 91],
}


def make_frame():
    rows = []
    for label, values in GROUPS.items():
        for value in values:
            rows.append({"组别": label, "成绩": value})
    return pd.DataFrame(rows)


class OneWayAnovaTest(unittest.TestCase):
    def test_known_values(self):
        result = one_way_anova(make_frame(), {"factor": "组别", "outcome": "成绩"}, {})
        statistics = result["statistics"]
        # 参考值来自 scipy.stats.f_oneway 与手算平方和
        self.assertAlmostEqual(statistics["F"], 36.603351955307254, places=9)
        self.assertAlmostEqual(statistics["p"], 7.802699518010083e-06, places=14)
        self.assertEqual(statistics["df_between"], 2)
        self.assertEqual(statistics["df_within"], 12)
        self.assertAlmostEqual(statistics["eta_squared"], 0.8591660110149493, places=10)
        self.assertAlmostEqual(
            statistics["ss_between"] + statistics["ss_within"], statistics["ss_total"], places=10
        )
        self.assertIn("显著", result["conclusion"])
        self.assertIn("C", result["conclusion"])

    def test_significance_star_in_table(self):
        result = one_way_anova(make_frame(), {"factor": "组别", "outcome": "成绩"}, {})
        anova_table = result["tables"][1]
        p_cells = [row[-1] for row in anova_table["rows"]]
        self.assertTrue(any("***" in cell for cell in p_cells))

    def test_group_with_single_observation_rejected(self):
        frame = pd.DataFrame({"组别": ["A", "A", "B", "B", "C"], "成绩": [1, 2, 3, 4, 5]})
        with self.assertRaises(ValueError):
            one_way_anova(frame, {"factor": "组别", "outcome": "成绩"}, {})

    def test_missing_spec(self):
        with self.assertRaises(ValueError):
            one_way_anova(make_frame(), {"factor": "组别"}, {})


if __name__ == "__main__":
    unittest.main()
