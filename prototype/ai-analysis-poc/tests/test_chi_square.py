from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd

from analysis.stat_methods import chi_square


def expand(observed):
    rows = []
    for row_index, row in enumerate(observed):
        for column_index, count in enumerate(row):
            rows.extend([{"行变量": f"R{row_index}", "列变量": f"C{column_index}"}] * count)
    return pd.DataFrame(rows)


class ChiSquareTest(unittest.TestCase):
    def test_known_2x2(self):
        observed = [[20, 30], [30, 20]]
        result = chi_square(expand(observed), {"row": "行变量", "column": "列变量"}, {})
        statistics = result["statistics"]
        self.assertAlmostEqual(statistics["chi2"], 4.0, places=10)
        self.assertAlmostEqual(statistics["p"], 0.04550026389635857, places=12)
        self.assertEqual(statistics["df"], 1)
        self.assertAlmostEqual(statistics["cramers_v"], 0.2, places=10)
        self.assertAlmostEqual(statistics["min_expected"], 25.0, places=8)
        self.assertEqual(statistics["cells_expected_below_5"], 0)
        self.assertIn("显著", result["conclusion"])

    def test_expected_frequency_warning(self):
        observed = [[15, 1], [1, 3]]
        result = chi_square(expand(observed), {"row": "行变量", "column": "列变量"}, {})
        statistics = result["statistics"]
        self.assertAlmostEqual(statistics["chi2"], 9.453125, places=10)
        self.assertAlmostEqual(statistics["p"], 0.002107896596638678, places=12)
        self.assertGreater(statistics["cells_expected_below_5"], 0)
        self.assertTrue(any("期望频数" in warning for warning in result["warnings"]))

    def test_invalid_cases(self):
        with self.assertRaises(ValueError):
            chi_square(pd.DataFrame({"a": ["x", "x"], "b": ["y", "y"]}), {"row": "a", "column": "b"}, {})
        with self.assertRaises(ValueError):
            chi_square(pd.DataFrame({"a": ["x", "y"]}), {"row": "a"}, {})


if __name__ == "__main__":
    unittest.main()
