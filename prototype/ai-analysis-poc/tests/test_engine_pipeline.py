from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import hashlib
import json

from analysis.data_loader import load_path
from analysis.demo import demo_options
from analysis.engine import SCHEMA_VERSION, run_analysis


class EnginePipelineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sample_path = ROOT / "data" / "sample_questionnaire.csv"
        cls.loaded = load_path(cls.sample_path)
        cls.document = run_analysis(
            cls.loaded.frame,
            demo_options(),
            source={**cls.loaded.source, "warnings": cls.loaded.warnings},
        )

    def test_schema_and_top_level_fields(self):
        document = self.document
        self.assertEqual(document["schema_version"], SCHEMA_VERSION)
        for key in ("meta", "dataset", "plan", "results", "summary", "report", "reproducibility", "limitations"):
            self.assertIn(key, document)
        self.assertEqual(document["meta"]["tool"]["name"], "mathhub-ai-analysis-poc")
        self.assertEqual(document["reproducibility"]["input_sha256"],
                         hashlib.sha256(self.sample_path.read_bytes()).hexdigest())
        self.assertTrue(document["reproducibility"]["deterministic"])
        self.assertEqual(len(document["results"]), 13)
        self.assertEqual(document["summary"]["n_tables"], 24)
        self.assertEqual(document["plan"]["source"], "explicit")
        self.assertGreater(len(document["limitations"]), 5)

    def test_every_result_has_contract_fields(self):
        for result in self.document["results"]:
            for key in ("id", "method", "method_label", "title", "n", "statistics", "tables", "conclusion", "warnings"):
                self.assertIn(key, result)
            self.assertTrue(result["title"])
            self.assertTrue(result["conclusion"])
            for table in result["tables"]:
                self.assertTrue(table["caption"].startswith("表 "))
                self.assertTrue(table["columns"])
                for row in table["rows"]:
                    self.assertEqual(len(row), len(table["columns"]))

    def test_table_numbers_are_sequential(self):
        numbers = [table["number"] for result in self.document["results"] for table in result["tables"]]
        self.assertEqual(numbers, list(range(1, len(numbers) + 1)))

    def test_key_statistics(self):
        by_method = {result["method"]: result for result in self.document["results"]}
        reliability = by_method["reliability"]["statistics"]["scales"]
        self.assertAlmostEqual(reliability["学习动机"]["alpha"], 0.804973943877446, places=8)
        self.assertAlmostEqual(reliability["学习策略"]["alpha"], 0.7980270906949352, places=8)
        kmo = by_method["kmo_bartlett"]["statistics"]
        self.assertAlmostEqual(kmo["kmo"], 0.7957941454553831, places=8)
        self.assertLess(kmo["bartlett_p"], 1e-20)
        t_test = by_method["independent_t_test"]["statistics"]
        self.assertLess(t_test["chosen_p"], 1e-4)
        self.assertEqual(t_test["used"], "student")
        anova = by_method["one_way_anova"]["statistics"]
        self.assertLess(anova["p"], 1e-6)
        chi = by_method["chi_square"]["statistics"]
        self.assertLess(chi["p"], 1e-6)
        correlation = by_method["correlation"]["statistics"]["pairs"]
        strongest = max(correlation, key=lambda item: abs(item["pearson_r"]))
        self.assertGreater(abs(strongest["pearson_r"]), 0.6)
        multiple = by_method["ols_multiple"]["statistics"]
        self.assertAlmostEqual(multiple["r2"], 0.466401055024372, places=8)
        self.assertLess(multiple["f_p"], 1e-10)
        normality = by_method["normality"]["statistics"]["variables"]
        self.assertAlmostEqual(normality["成绩"]["p"], 0.47917913589425276, places=8)
        self.assertFalse(normality["每周学习时长"]["normal"])

    def test_json_serializable(self):
        payload = json.dumps(self.document, ensure_ascii=False)
        self.assertGreater(len(payload), 20000)
        reloaded = json.loads(payload)
        self.assertEqual(reloaded["schema_version"], SCHEMA_VERSION)

    def test_deterministic_results(self):
        second = run_analysis(self.loaded.frame, demo_options(), source=self.loaded.source)
        first_results = json.dumps(self.document["results"], ensure_ascii=False, sort_keys=True)
        second_results = json.dumps(second["results"], ensure_ascii=False, sort_keys=True)
        self.assertEqual(first_results, second_results)

    def test_auto_plan_runs(self):
        auto_document = run_analysis(self.loaded.frame, {"scales": demo_options()["scales"]},
                                     source=self.loaded.source)
        self.assertEqual(auto_document["plan"]["source"], "auto")
        self.assertGreaterEqual(len(auto_document["results"]), 4)
        methods = {result["method"] for result in auto_document["results"]}
        self.assertIn("descriptives", methods)
        self.assertIn("correlation", methods)

    def test_invalid_options_raise(self):
        with self.assertRaises(ValueError):
            run_analysis(self.loaded.frame, {"analyses": [{"method": "not_a_method"}]})
        with self.assertRaises(ValueError):
            run_analysis(self.loaded.frame, {"analyses": [{"method": "independent_t_test", "outcome": "成绩"}]})
        with self.assertRaises(ValueError):
            run_analysis(self.loaded.frame, {"analyses": [{"method": "reliability"}]})

    def test_text_variable_detection(self):
        suggestion = next(variable for variable in self.document["dataset"]["variables"] if variable["name"] == "建议")
        self.assertEqual(suggestion["type"], "text")
        self.assertEqual(suggestion["role"], "text")
        self.assertGreater(suggestion["n_missing"], 100)


if __name__ == "__main__":
    unittest.main()
