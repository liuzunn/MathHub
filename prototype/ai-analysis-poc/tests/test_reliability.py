from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd

from analysis.demo import demo_options
from analysis.stat_methods import kmo_bartlett, reliability
from analysis.data_loader import load_path


class CronbachAlphaTest(unittest.TestCase):
    def test_perfect_consistency(self):
        base = np.array([1, 2, 3, 4, 5, 1, 2, 3, 4, 5], dtype=float)
        frame = pd.DataFrame({"Q1": base, "Q2": base, "Q3": base, "Q4": base})
        result = reliability(frame, {"scales": [{"name": "测试量表", "items": ["Q1", "Q2", "Q3", "Q4"]}]}, {})
        self.assertAlmostEqual(result["statistics"]["scales"]["测试量表"]["alpha"], 1.0, places=10)

    def test_known_alpha_formula(self):
        rng = np.random.default_rng(2024)
        frame = pd.DataFrame({
            "Q1": rng.integers(1, 6, 120),
            "Q2": rng.integers(1, 6, 120),
            "Q3": rng.integers(1, 6, 120),
            "Q4": rng.integers(1, 6, 120),
        })
        result = reliability(frame, {"scales": [{"name": "S", "items": ["Q1", "Q2", "Q3", "Q4"]}]}, {})
        matrix = frame.to_numpy(dtype=float)
        k = 4
        covariance = np.cov(matrix, rowvar=False)
        expected = k / (k - 1) * (1 - np.trace(covariance) / covariance.sum())
        self.assertAlmostEqual(result["statistics"]["scales"]["S"]["alpha"], expected, places=10)
        item_stats = result["statistics"]["scales"]["S"]["item_stats"]
        self.assertEqual(len(item_stats), 4)
        for item in item_stats:
            self.assertIn("corrected_item_total", item)
            self.assertIn("alpha_if_deleted", item)
        self.assertGreaterEqual(len(result["tables"]), 2)

    def test_one_item_scale_rejected(self):
        frame = pd.DataFrame({"Q1": [1, 2, 3, 4, 5]})
        with self.assertRaises(ValueError):
            reliability(frame, {"scales": [{"name": "S", "items": ["Q1"]}]}, {})


class KmoBartlettTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sample = ROOT / "data" / "sample_questionnaire.csv"
        cls.data = load_path(sample)
        cls.items = [f"Q{i}" for i in range(1, 9)]

    def test_kmo_and_bartlett_on_sample(self):
        result = kmo_bartlett(self.data.frame, {"items": self.items}, {"scales": []})
        statistics = result["statistics"]
        # 参考值由独立 numpy 实现交叉验证（见 scripts/check_numbers.py）
        self.assertAlmostEqual(statistics["kmo"], 0.7957941454553831, places=8)
        self.assertGreater(statistics["bartlett_chi2"], 100)
        self.assertLess(statistics["bartlett_p"], 1e-20)
        self.assertEqual(len(statistics["msa"]), 8)
        self.assertGreater(statistics["determinant"], 0.0)
        self.assertTrue(any(table["number"] == 0 for table in result["tables"]))

    def test_singular_matrix_rejected(self):
        frame = pd.DataFrame({"Q1": [1, 2, 3, 4, 5, 6, 7, 8], "Q2": [1, 2, 3, 4, 5, 6, 7, 8]})
        with self.assertRaises(ValueError):
            kmo_bartlett(frame, {"items": ["Q1", "Q2"]}, {})

    def test_kmo_requires_enough_items(self):
        frame = pd.DataFrame({"Q1": range(20)})
        with self.assertRaises(ValueError):
            kmo_bartlett(frame, {"items": ["Q1"]}, {})


if __name__ == "__main__":
    unittest.main()
