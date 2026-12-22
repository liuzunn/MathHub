from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd

from analysis.stat_methods import correlation


class CorrelationTest(unittest.TestCase):
    def setUp(self):
        self.frame = pd.DataFrame({
            "x": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
            "y": [2, 1, 4, 3, 6, 5, 8, 7, 10, 9],
        })

    def test_known_values(self):
        result = correlation(self.frame, {
            "pairs": [["x", "y"]],
            "methods": ["pearson", "spearman"],
        }, {})
        pair = result["statistics"]["pairs"][0]
        # 参考值来自 scipy.stats.pearsonr / spearmanr
        self.assertAlmostEqual(pair["pearson_r"], 0.9393939393939389, places=10)
        self.assertAlmostEqual(pair["pearson_p"], 5.484052998513792e-05, places=15)
        self.assertAlmostEqual(pair["spearman_rho"], 0.9393939393939393, places=10)
        self.assertAlmostEqual(pair["spearman_p"], 5.4840529985136686e-05, places=15)
        self.assertEqual(pair["n"], 10)
        self.assertIn("显著", result["conclusion"])
        self.assertIn("相关不等于因果", result["conclusion"])

    def test_listwise_missing(self):
        frame = pd.DataFrame({"x": [1, 2, None, 4, 5, 6], "y": [2, None, 6, 8, 10, 12]})
        result = correlation(frame, {"pairs": [["x", "y"]]}, {})
        self.assertEqual(result["statistics"]["pairs"][0]["n"], 4)
        self.assertEqual(result["tables"][0]["columns"][1], "N")

    def test_pearson_only_table_columns(self):
        result = correlation(self.frame, {"pairs": [["x", "y"]], "methods": ["pearson"]}, {})
        self.assertEqual(result["tables"][0]["columns"], ["变量对", "N", "Pearson r", "p"])
        result = correlation(self.frame, {"pairs": [["x", "y"]], "methods": ["spearman"]}, {})
        self.assertEqual(result["tables"][0]["columns"], ["变量对", "N", "Spearman ρ", "p"])

    def test_negative_correlation(self):
        frame = pd.DataFrame({"a": [1, 2, 3, 4, 5, 6, 7, 8], "b": [8, 7, 6, 5, 4, 3, 2, 1]})
        result = correlation(frame, {"pairs": [["a", "b"]]}, {})
        self.assertAlmostEqual(result["statistics"]["pairs"][0]["pearson_r"], -1.0, places=10)
        self.assertEqual(result["statistics"]["pairs"][0]["pearson_p"], 0.0)

    def test_invalid_spec(self):
        with self.assertRaises(ValueError):
            correlation(self.frame, {}, {})
        with self.assertRaises(ValueError):
            correlation(self.frame, {"pairs": [["x"]]}, {})


if __name__ == "__main__":
    unittest.main()
