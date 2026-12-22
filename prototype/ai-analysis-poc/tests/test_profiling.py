from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import hashlib
import tempfile

import numpy as np
import pandas as pd

from analysis.data_loader import DataLoadError, load_bytes
from analysis.profiling import build_profile, infer_variable_type


def make_frame() -> pd.DataFrame:
    return pd.DataFrame({
        "编号": [f"S{i:04d}" for i in range(30)],
        "性别": ["男", "女"] * 15,
        "年级": ["大一", "大二", "大三", "大四"] * 7 + ["大一", "大二"],
        "年龄": [18 + i % 8 for i in range(30)],
        "Q1": [1 + i % 5 for i in range(30)],
        "Q2": [2 + (i * 3) % 4 for i in range(30)],
        "成绩": [60 + i * 0.5 for i in range(30)],
        "建议": [
            ["希望增加更多案例驱动的课堂练习", "建议提供课后答疑回放",
             "希望补充真实数据分析项目", "希望增加编程实操环节"][(i // 5) % 4]
            if i % 5 == 0 else None
            for i in range(30)
        ],
    })


class TypeInferenceTest(unittest.TestCase):
    def test_infer_types(self):
        frame = make_frame()
        self.assertEqual(infer_variable_type(frame["编号"], "编号"), "id")
        self.assertEqual(infer_variable_type(frame["性别"], "性别"), "nominal")
        self.assertEqual(infer_variable_type(frame["年级"], "年级"), "ordinal")
        self.assertEqual(infer_variable_type(frame["年龄"], "年龄"), "continuous")
        self.assertEqual(infer_variable_type(frame["Q1"], "Q1", is_scale_item=True), "ordinal")
        self.assertEqual(infer_variable_type(frame["建议"], "建议"), "text")

    def test_declared_type_override(self):
        frame = make_frame()
        self.assertEqual(infer_variable_type(frame["年龄"], "年龄", declared="ordinal"), "ordinal")
        with self.assertRaises(ValueError):
            infer_variable_type(frame["年龄"], "年龄", declared="unknown")


class ProfileTest(unittest.TestCase):
    def test_profile_fields_and_roles(self):
        profile = build_profile(make_frame(), {
            "scales": [{"name": "动机", "items": ["Q1", "Q2"]}],
            "variable_types": {"建议": "text"},
            "roles": {"建议": "text"},
        })
        self.assertEqual(profile["n_rows"], 30)
        self.assertEqual(profile["n_columns"], 8)
        by_name = {variable["name"]: variable for variable in profile["variables"]}
        self.assertEqual(by_name["编号"]["type"], "id")
        self.assertEqual(by_name["性别"]["role"], "group")
        self.assertEqual(by_name["Q1"]["role"], "scale_item")
        self.assertEqual(by_name["建议"]["type"], "text")
        self.assertIn("stats", by_name["成绩"])
        self.assertAlmostEqual(by_name["成绩"]["stats"]["mean"], 67.25, places=2)
        self.assertTrue(by_name["性别"]["levels"])
        self.assertAlmostEqual(by_name["性别"]["levels"][0]["percent"], 50.0, places=1)

    def test_missing_value_warning(self):
        profile = build_profile(make_frame(), {})
        suggestion = next(v for v in profile["variables"] if v["name"] == "建议")
        self.assertEqual(suggestion["n_missing"], 24)
        self.assertTrue(any("缺失率" in warning for warning in suggestion["warnings"]))

    def test_small_sample_warning(self):
        profile = build_profile(make_frame().head(8), {})
        self.assertTrue(any("样本量" in warning for warning in profile["warnings"]))

    def test_invalid_declaration_raises(self):
        with self.assertRaises(ValueError):
            build_profile(make_frame(), {"variable_types": {"成绩": "foo"}})


class DataLoaderTest(unittest.TestCase):
    def test_csv_encoding_missing_and_numeric_coercion(self):
        raw = (
            "姓名,成绩,性别,备注\n"
            "张三,88,男,NA\n"
            "李四,-,女,很好\n"
            "王五,92.5,男,\n"
        ).encode("utf-8-sig")
        loaded = load_bytes(raw, "测试.csv")
        self.assertEqual(loaded.source["encoding"], "utf-8-sig")
        self.assertEqual(loaded.source["sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(loaded.source["n_rows"], 3)
        self.assertTrue(pd.api.types.is_numeric_dtype(loaded.frame["成绩"]))
        self.assertEqual(int(loaded.frame["成绩"].isna().sum()), 1)
        self.assertEqual(int(loaded.frame["备注"].isna().sum()), 2)
        self.assertIsNone(loaded.source["sheet"])

    def test_custom_missing_tokens(self):
        raw = "a,b\n1,未知\n2,x\n".encode("utf-8")
        loaded = load_bytes(raw, "a.csv", missing_tokens=["未知", ""])
        self.assertEqual(int(loaded.frame["b"].isna().sum()), 1)

    def test_xlsx_multiple_sheets(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "multi.xlsx"
            with pd.ExcelWriter(path, engine="openpyxl") as writer:
                pd.DataFrame({"x": [1, 2, 3]}).to_excel(writer, sheet_name="第一表", index=False)
                pd.DataFrame({"y": [4, 5, 6]}).to_excel(writer, sheet_name="第二表", index=False)
            data = path.read_bytes()

            loaded = load_bytes(data, path.name, sheet="第二表")
            self.assertEqual(loaded.source["sheet"], "第二表")
            self.assertEqual(loaded.source["sheet_names"], ["第一表", "第二表"])
            self.assertEqual(list(loaded.frame.columns), ["y"])

            loaded_by_index = load_bytes(data, path.name, sheet=1)
            self.assertEqual(loaded_by_index.source["sheet"], "第二表")

            default_loaded = load_bytes(data, path.name)
            self.assertEqual(default_loaded.source["sheet"], "第一表")
            self.assertTrue(any("多个工作表" in warning for warning in default_loaded.warnings))

            with self.assertRaises(DataLoadError):
                load_bytes(data, path.name, sheet="不存在")

    def test_unsupported_type(self):
        with self.assertRaises(DataLoadError):
            load_bytes(b"abc", "data.xls")

    def test_empty_file(self):
        with self.assertRaises(DataLoadError):
            load_bytes(b"", "empty.csv")


if __name__ == "__main__":
    unittest.main()
