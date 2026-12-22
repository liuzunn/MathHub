from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd

from analysis.stat_methods import ols_regression

SIMPLE = pd.DataFrame({"x": [1, 2, 3, 4, 5], "y": [2, 4, 5, 4, 5]})


class RegressionTest(unittest.TestCase):
    def test_simple_regression_known_values(self):
        result = ols_regression(SIMPLE, {"dependent": "y", "predictors": ["x"]}, {})
        statistics = result["statistics"]
        coefficients = {item["term"]: item for item in statistics["coefficients"]}
        self.assertAlmostEqual(coefficients["(常量)"]["B"], 2.2, places=10)
        self.assertAlmostEqual(coefficients["x"]["B"], 0.6, places=10)
        self.assertAlmostEqual(coefficients["x"]["se"], 0.28284271247461906, places=10)
        self.assertAlmostEqual(coefficients["x"]["t"], 2.1213203435596424, places=10)
        self.assertAlmostEqual(coefficients["x"]["p"], 0.12402706265755467, places=12)
        self.assertAlmostEqual(statistics["r2"], 0.6, places=12)
        self.assertAlmostEqual(statistics["adj_r2"], 0.4666666666666667, places=10)
        self.assertAlmostEqual(statistics["f"], 4.5, places=10)
        self.assertAlmostEqual(statistics["f_p"], 0.12402706265755467, places=12)
        self.assertEqual(statistics["df_model"], 1)
        self.assertEqual(statistics["df_resid"], 3)
        self.assertAlmostEqual(statistics["se_estimate"], 0.8944271909999159, places=10)
        self.assertEqual(result["method"], "ols_simple")
        self.assertGreaterEqual(len(result["tables"]), 2)

    def test_multiple_regression_matches_numpy(self):
        rng = np.random.default_rng(7)
        x1 = rng.normal(10, 2, 60)
        x2 = rng.normal(5, 1, 60)
        y = 3 + 1.5 * x1 - 2.0 * x2 + rng.normal(0, 2, 60)
        frame = pd.DataFrame({"y": y, "x1": x1, "x2": x2})
        result = ols_regression(frame, {"dependent": "y", "predictors": ["x1", "x2"]}, {})
        design = np.column_stack([np.ones(60), x1, x2])
        beta, *_ = np.linalg.lstsq(design, y, rcond=None)
        residuals = y - design @ beta
        n, p = design.shape
        mse = residuals @ residuals / (n - p)
        se = np.sqrt(np.diag(np.linalg.inv(design.T @ design) * mse))
        r2 = 1 - (residuals @ residuals) / np.sum((y - y.mean()) ** 2)
        statistics = result["statistics"]
        coefficients = {item["term"]: item for item in statistics["coefficients"]}
        for index, term in enumerate(["(常量)", "x1", "x2"]):
            self.assertAlmostEqual(coefficients[term]["B"], float(beta[index]), places=9)
            self.assertAlmostEqual(coefficients[term]["se"], float(se[index]), places=9)
        self.assertAlmostEqual(statistics["r2"], float(r2), places=10)
        self.assertAlmostEqual(
            statistics["adj_r2"],
            1 - (1 - r2) * (n - 1) / (n - p),
            places=10,
        )
        self.assertGreater(statistics["r2"], 0.65)
        self.assertLess(statistics["f_p"], 1e-10)
        self.assertEqual(result["method"], "ols_multiple")

    def test_categorical_predictor_dummy(self):
        frame = pd.DataFrame({
            "性别": ["男", "女"] * 15,
            "成绩": [70 + (3 if i % 2 else 0) + (i % 4) for i in range(30)],
        })
        result = ols_regression(frame, {"dependent": "成绩", "predictors": ["性别"]}, {})
        terms = [item["term"] for item in result["statistics"]["coefficients"]]
        # 分类水平按字典序编码，"女" 排在 "男" 之前，故参照组为 "女"
        self.assertIn("性别=男", terms)
        self.assertNotIn("性别=女", terms)
        self.assertEqual(result["statistics"]["dummy_groups"][0]["reference"], "女")

    def test_high_vif_warning(self):
        rng = np.random.default_rng(11)
        x1 = np.linspace(1, 50, 50)
        x2 = x1 * 2 + rng.normal(0, 0.01, 50)
        y = 2 * x1 + 3 * x2 + rng.normal(0, 0.5, 50)
        result = ols_regression(pd.DataFrame({"y": y, "x1": x1, "x2": x2}),
                                {"dependent": "y", "predictors": ["x1", "x2"]}, {})
        self.assertTrue(any("多重共线性" in warning for warning in result["warnings"]))

    def test_too_few_observations(self):
        frame = pd.DataFrame({"y": [1, 2, 3], "x1": [1, 2, 3], "x2": [2, 1, 3]})
        with self.assertRaises(ValueError):
            ols_regression(frame, {"dependent": "y", "predictors": ["x1", "x2"]}, {})

    def test_non_numeric_dependent(self):
        frame = pd.DataFrame({"y": ["高", "低", "高", "低"], "x": [1, 2, 3, 4]})
        with self.assertRaises(ValueError):
            ols_regression(frame, {"dependent": "y", "predictors": ["x"]}, {})

    def test_missing_arguments(self):
        with self.assertRaises(ValueError):
            ols_regression(SIMPLE, {"dependent": "y"}, {})


if __name__ == "__main__":
    unittest.main()
