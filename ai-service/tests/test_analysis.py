"""ai-service 分析包契约测试：engine / profile / data loader / 内部路由。

沿用 prototype/ai-analysis-poc/tests 的 engine/report/router 用例，改为在
ai-service 包路径（app.analysis.*）下运行。

惰性依赖约定（docs/analysis/02 §5.2、§11）
------------------------------------------
* 模块顶层只 import 标准库；numpy / pandas / openpyxl 用 importlib.util.find_spec
  探测，并用 @unittest.skipUnless 守卫数值用例；
* 数值依赖的 import 全部放在 setUpClass / 测试方法内；只装
  requirements-parser.txt 时本模块仍可被收集，数值用例自动 skip。
"""
from __future__ import annotations

import importlib.util
import io
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SAMPLE_CSV = ROOT / "tests" / "data" / "sample_questionnaire.csv"
TEST_KEY = "test-key"
DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

NUMERIC_MODULES = ("numpy", "pandas", "openpyxl")
HAVE_DEPS = all(importlib.util.find_spec(module) is not None for module in NUMERIC_MODULES)
HAVE_HTTP = importlib.util.find_spec("httpx") is not None
HAVE_APP_IMPORT = all(
    importlib.util.find_spec(module) is not None
    for module in ("fastapi", "docx", "pptx", "pypdf")
)

DEPS_REASON = "需要 numpy/pandas/openpyxl 分析依赖（requirements.txt）"
DOCX_REQUIRED_FIELDS = {
    "schema_version",
    "meta",
    "dataset",
    "plan",
    "results",
    "summary",
    "report",
    "reproducibility",
    "limitations",
}
# 批 B §1.1：/run 响应在 POC 文档上追加的三个顶层字段（additive，POC 字段不变）。
INTERPRETATION_FIELDS = {"interpretation", "interpretation_error", "model"}


def _make_frame():
    """POC profiling 测试用小型 DataFrame（pandas 在函数内惰性 import）。"""
    import pandas as pd

    return pd.DataFrame(
        {
            "编号": [f"S{i:04d}" for i in range(30)],
            "性别": ["男", "女"] * 15,
            "年级": ["大一", "大二", "大三", "大四"] * 7 + ["大一", "大二"],
            "年龄": [18 + i % 8 for i in range(30)],
            "Q1": [1 + i % 5 for i in range(30)],
            "Q2": [2 + (i * 3) % 4 for i in range(30)],
            "成绩": [60 + i * 0.5 for i in range(30)],
            "建议": [
                [
                    "希望增加更多案例驱动的课堂练习",
                    "建议提供课后答疑回放",
                    "希望补充真实数据分析项目",
                    "希望增加编程实操环节",
                ][(i // 5) % 4]
                if i % 5 == 0
                else None
                for i in range(30)
            ],
        }
    )


def _load_sample():
    from app.analysis.data_loader import load_path

    return load_path(SAMPLE_CSV)


def _demo_options():
    from app.analysis.demo import demo_options

    return demo_options()


def _run_demo_document():
    from app.analysis.engine import run_analysis

    loaded = _load_sample()
    return loaded, run_analysis(
        loaded.frame,
        _demo_options(),
        source={**loaded.source, "warnings": loaded.warnings},
    )


class _FakeOllamaResponse:
    """mock Ollama /api/chat 的最小 response（context manager + read）。"""

    def __init__(self, body):
        self._body = json.dumps(body, ensure_ascii=False).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


# ---------------------------------------------------------------------------
# 惰性 import 回归（parser-only 环境即可运行）
# ---------------------------------------------------------------------------
@unittest.skipUnless(HAVE_APP_IMPORT, "需要 fastapi/python-docx/python-pptx/pypdf 才能 import app.main")
class LazyImportTest(unittest.TestCase):
    def test_app_main_import_does_not_load_numeric_dependencies(self):
        code = (
            "import app.main, sys; "
            "bad=[m for m in ('numpy','pandas','openpyxl') if m in sys.modules]; "
            "engine='app.analysis.engine' in sys.modules; "
            "print('bad=', bad, 'engine=', engine); "
            "raise SystemExit(1 if bad or engine else 0)"
        )
        environment = dict(os.environ)
        environment.pop("AI_INTERNAL_KEY", None)
        environment["PYTHONPATH"] = str(ROOT) + os.pathsep + environment.get("PYTHONPATH", "")
        completed = subprocess.run(
            [sys.executable, "-c", code],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=environment,
            timeout=180,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)


# ---------------------------------------------------------------------------
# 引擎契约（移植 POC test_engine_pipeline）
# ---------------------------------------------------------------------------
@unittest.skipUnless(HAVE_DEPS, DEPS_REASON)
class EnginePipelineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import hashlib

        cls.sample_bytes = SAMPLE_CSV.read_bytes()
        cls.sample_sha256 = hashlib.sha256(cls.sample_bytes).hexdigest()
        cls.loaded, cls.document = _run_demo_document()

    def test_schema_matches_poc_result_contract(self):
        document = self.document
        from app.analysis.engine import SCHEMA_VERSION

        self.assertEqual(document["schema_version"], SCHEMA_VERSION)
        self.assertEqual(document["schema_version"], "mathhub.analysis.result/1.0")
        self.assertEqual(set(document), DOCX_REQUIRED_FIELDS)
        for key in ("meta", "dataset", "plan", "results", "summary", "report", "reproducibility", "limitations"):
            self.assertIn(key, document)
        self.assertEqual(document["meta"]["tool"]["name"], "mathhub-ai-analysis-poc")
        self.assertEqual(document["reproducibility"]["input_sha256"], self.sample_sha256)
        self.assertTrue(document["reproducibility"]["deterministic"])
        self.assertEqual(len(document["results"]), 13)
        self.assertEqual(document["summary"]["n_tables"], 24)
        self.assertEqual(document["plan"]["source"], "explicit")
        self.assertGreater(len(document["limitations"]), 5)
        self.assertEqual(
            set(document["dataset"]),
            {"n_rows", "n_columns", "n_complete_rows", "missing_cells", "missing_rate", "counts", "variables", "warnings"},
        )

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

    def test_key_statistics_match_poc_golden_values(self):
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
        self.assertEqual(reloaded["schema_version"], "mathhub.analysis.result/1.0")

    def test_deterministic_results(self):
        from app.analysis.engine import run_analysis

        second = run_analysis(self.loaded.frame, _demo_options(), source=self.loaded.source)
        first_results = json.dumps(self.document["results"], ensure_ascii=False, sort_keys=True)
        second_results = json.dumps(second["results"], ensure_ascii=False, sort_keys=True)
        self.assertEqual(first_results, second_results)

    def test_auto_plan_runs(self):
        from app.analysis.engine import run_analysis

        auto_document = run_analysis(
            self.loaded.frame, {"scales": _demo_options()["scales"]}, source=self.loaded.source
        )
        self.assertEqual(auto_document["plan"]["source"], "auto")
        self.assertGreaterEqual(len(auto_document["results"]), 4)
        methods = {result["method"] for result in auto_document["results"]}
        self.assertIn("descriptives", methods)
        self.assertIn("correlation", methods)

    def test_invalid_options_raise_value_error(self):
        from app.analysis.engine import run_analysis

        with self.assertRaises(ValueError):
            run_analysis(self.loaded.frame, {"analyses": [{"method": "not_a_method"}]})
        with self.assertRaises(ValueError):
            run_analysis(self.loaded.frame, {"analyses": [{"method": "independent_t_test", "outcome": "成绩"}]})
        with self.assertRaises(ValueError):
            run_analysis(self.loaded.frame, {"analyses": [{"method": "reliability"}]})

    def test_text_variable_detection(self):
        suggestion = next(
            variable for variable in self.document["dataset"]["variables"] if variable["name"] == "建议"
        )
        self.assertEqual(suggestion["type"], "text")
        self.assertEqual(suggestion["role"], "text")
        self.assertGreater(suggestion["n_missing"], 100)


# ---------------------------------------------------------------------------
# 数据读取变量识别（移植 POC test_profiling / test_engine_pipeline 相关用例）
# ---------------------------------------------------------------------------
@unittest.skipUnless(HAVE_DEPS, DEPS_REASON)
class ProfilingTest(unittest.TestCase):
    def test_infer_types_and_declared_override(self):
        from app.analysis.profiling import infer_variable_type

        frame = _make_frame()
        self.assertEqual(infer_variable_type(frame["编号"], "编号"), "id")
        self.assertEqual(infer_variable_type(frame["性别"], "性别"), "nominal")
        self.assertEqual(infer_variable_type(frame["年级"], "年级"), "ordinal")
        self.assertEqual(infer_variable_type(frame["年龄"], "年龄"), "continuous")
        self.assertEqual(infer_variable_type(frame["Q1"], "Q1", is_scale_item=True), "ordinal")
        self.assertEqual(infer_variable_type(frame["建议"], "建议"), "text")
        self.assertEqual(infer_variable_type(frame["年龄"], "年龄", declared="ordinal"), "ordinal")
        with self.assertRaises(ValueError):
            infer_variable_type(frame["年龄"], "年龄", declared="unknown")

    def test_profile_fields_roles_and_warnings(self):
        from app.analysis.profiling import build_profile

        profile = build_profile(
            _make_frame(),
            {
                "scales": [{"name": "动机", "items": ["Q1", "Q2"]}],
                "variable_types": {"建议": "text"},
                "roles": {"建议": "text"},
            },
        )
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
        self.assertTrue(any("缺失率" in warning for warning in by_name["建议"]["warnings"]))
        self.assertTrue(any("样本量" in warning for warning in build_profile(_make_frame().head(8), {})["warnings"]))

    def test_invalid_declaration_raises(self):
        from app.analysis.profiling import build_profile

        with self.assertRaises(ValueError):
            build_profile(_make_frame(), {"variable_types": {"成绩": "foo"}})


@unittest.skipUnless(HAVE_DEPS, DEPS_REASON)
class DataLoaderTest(unittest.TestCase):
    def test_csv_encoding_missing_and_numeric_coercion(self):
        import hashlib

        import pandas as pd

        from app.analysis.data_loader import load_bytes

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
        from app.analysis.data_loader import load_bytes

        raw = "a,b\n1,未知\n2,x\n".encode("utf-8")
        loaded = load_bytes(raw, "a.csv", missing_tokens=["未知", ""])
        self.assertEqual(int(loaded.frame["b"].isna().sum()), 1)

    def test_xlsx_multiple_sheets(self):
        import tempfile

        import pandas as pd

        from app.analysis.data_loader import DataLoadError, load_bytes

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

    def test_unsupported_and_empty_file(self):
        from app.analysis.data_loader import DataLoadError, load_bytes

        with self.assertRaises(DataLoadError):
            load_bytes(b"abc", "data.xls")
        with self.assertRaises(DataLoadError):
            load_bytes(b"", "empty.csv")


# ---------------------------------------------------------------------------
# 内部路由（移植 POC test_router，按 docs/analysis/06 §1.2 契约调整）
# ---------------------------------------------------------------------------
@unittest.skipUnless(HAVE_DEPS and HAVE_HTTP, "需要 fastapi/httpx 与 numpy/pandas 分析依赖")
class AnalysisRouterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._previous_key = os.environ.get("AI_INTERNAL_KEY")
        os.environ["AI_INTERNAL_KEY"] = TEST_KEY
        # 批 B：默认关闭 AI 解读，避免测试进程访问真实 Ollama；需要解读的用例单独打开。
        cls._previous_interpret = os.environ.get("AI_ANALYSIS_INTERPRET")
        os.environ["AI_ANALYSIS_INTERPRET"] = "0"
        try:
            from fastapi.testclient import TestClient

            from app.main import app
        except ImportError as exc:  # pragma: no cover - 环境缺依赖时跳过
            raise unittest.SkipTest(f"FastAPI/httpx 不可用：{exc}")
        cls.client = TestClient(app)
        cls.headers = {"X-MathHub-Internal-Key": TEST_KEY}
        cls.sample = SAMPLE_CSV.read_bytes()
        _, cls.document = _run_demo_document()

    @classmethod
    def tearDownClass(cls):
        if cls._previous_key is None:
            os.environ.pop("AI_INTERNAL_KEY", None)
        else:
            os.environ["AI_INTERNAL_KEY"] = cls._previous_key
        if cls._previous_interpret is None:
            os.environ.pop("AI_ANALYSIS_INTERPRET", None)
        else:
            os.environ["AI_ANALYSIS_INTERPRET"] = cls._previous_interpret

    def _files(self):
        return {"file": ("sample.csv", self.sample, "text/csv")}

    def test_requires_internal_key(self):
        self.assertEqual(self.client.get("/internal/analysis/methods").status_code, 401)
        self.assertEqual(self.client.post("/internal/analysis/profile", files=self._files()).status_code, 401)
        self.assertEqual(self.client.post("/internal/analysis/run", files=self._files()).status_code, 401)
        self.assertEqual(
            self.client.post("/internal/analysis/report", json={"document": self.document}).status_code, 401
        )
        wrong = {"X-MathHub-Internal-Key": "wrong-key"}
        self.assertEqual(self.client.get("/internal/analysis/methods", headers=wrong).status_code, 401)

    def test_profile_endpoint(self):
        options = {"scales": [{"name": "动机", "items": ["Q1", "Q2"]}]}
        response = self.client.post(
            "/internal/analysis/profile",
            files=self._files(),
            data={"options": json.dumps(options, ensure_ascii=False)},
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 200, response.text[:500])
        payload = response.json()
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["schema_version"], "mathhub.analysis.result/1.0")
        self.assertEqual(payload["dataset"]["n_rows"], 176)
        self.assertEqual(payload["dataset"]["n_columns"], 21)
        self.assertEqual(payload["dataset"]["variables"][0]["name"], "编号")
        self.assertIsInstance(payload["warnings"], list)
        import hashlib

        self.assertEqual(payload["source"]["sha256"], hashlib.sha256(self.sample).hexdigest())

    def test_profile_accepts_run_request_aliases(self):
        options = {"typeOverrides": {"成绩": "ordinal", "建议": "text"}, "mode": "auto", "goal": "类型覆盖"}
        response = self.client.post(
            "/internal/analysis/profile",
            files=self._files(),
            data={"options": json.dumps(options, ensure_ascii=False)},
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 200, response.text[:500])
        by_name = {variable["name"]: variable for variable in response.json()["dataset"]["variables"]}
        self.assertEqual(by_name["成绩"]["type"], "ordinal")
        self.assertEqual(by_name["建议"]["type"], "text")

    def test_run_endpoint_returns_poc_result_document(self):
        options = {
            "mode": "explicit",
            "goal": "性别与成绩分析",
            "analyses": [
                {"method": "descriptives", "numeric": ["成绩"], "categorical": ["性别"]},
                {"method": "independent_t_test", "group": "性别", "outcome": "成绩"},
            ],
            "alpha": 0.05,
            "includeInterpretation": True,
        }
        response = self.client.post(
            "/internal/analysis/run",
            files=self._files(),
            data={"options": json.dumps(options, ensure_ascii=False)},
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 200, response.text[:800])
        document = response.json()
        # 生产契约 additive：POC 字段必须全部保留，新增字段只允许批 B 的三个。
        self.assertTrue(DOCX_REQUIRED_FIELDS.issubset(document))
        self.assertEqual(set(document) - DOCX_REQUIRED_FIELDS, INTERPRETATION_FIELDS)
        self.assertIsNone(document["interpretation"])
        self.assertIsNone(document["interpretation_error"])
        self.assertIsNone(document["model"])
        self.assertEqual(document["schema_version"], "mathhub.analysis.result/1.0")
        self.assertEqual(len(document["results"]), 2)
        self.assertEqual(document["results"][1]["method"], "independent_t_test")
        self.assertEqual(document["results"][1]["statistics"]["used"], "student")
        self.assertEqual(document["plan"]["source"], "explicit")
        self.assertEqual(document["report"]["title"], "性别与成绩分析")
        self.assertEqual(document["meta"]["options"]["alpha"], 0.05)
        self.assertTrue(document["meta"]["options"]["includeInterpretation"])
        self.assertEqual(document["dataset"]["n_rows"], 176)

    def test_run_appends_interpretation_when_llm_mocked(self):
        """批 B §1.1：mock Ollama 后 /run 顶层出现 interpretation/model，统计字段不变。"""
        content = "本次分析有效样本 N=176，共完成 2 项分析，结果见统计表。"

        def fake_urlopen(request, timeout=None):
            return _FakeOllamaResponse(
                {"model": "mock-model", "message": {"role": "assistant", "content": content}}
            )

        options = {
            "mode": "explicit",
            "analyses": [
                {"method": "descriptives", "numeric": ["成绩"], "categorical": ["性别"]},
                {"method": "independent_t_test", "group": "性别", "outcome": "成绩"},
            ],
            "includeInterpretation": True,
        }
        previous = os.environ.get("AI_ANALYSIS_INTERPRET")
        os.environ["AI_ANALYSIS_INTERPRET"] = "1"
        try:
            from unittest import mock

            with mock.patch("app.analysis.narrative.urllib.request.urlopen", side_effect=fake_urlopen):
                response = self.client.post(
                    "/internal/analysis/run",
                    files=self._files(),
                    data={"options": json.dumps(options, ensure_ascii=False)},
                    headers=self.headers,
                )
        finally:
            if previous is None:
                os.environ.pop("AI_ANALYSIS_INTERPRET", None)
            else:
                os.environ["AI_ANALYSIS_INTERPRET"] = previous
        self.assertEqual(response.status_code, 200, response.text[:800])
        document = response.json()
        self.assertTrue(DOCX_REQUIRED_FIELDS.issubset(document))
        self.assertEqual(set(document) - DOCX_REQUIRED_FIELDS, INTERPRETATION_FIELDS)
        self.assertIsNone(document["interpretation_error"])
        self.assertEqual(document["model"], "mock-model")
        self.assertTrue(document["interpretation"].startswith("本次分析有效样本 N=176"))
        self.assertTrue(document["interpretation"].endswith("以上解读由 AI 生成，仅供参考，需人工核对"))
        # 统计结果与批 A 完全一致（解读只是增量字段）
        self.assertEqual(len(document["results"]), 2)
        self.assertEqual(document["results"][1]["method"], "independent_t_test")
        self.assertEqual(document["results"][1]["statistics"]["used"], "student")
        self.assertEqual(document["dataset"]["n_rows"], 176)

    def test_run_accepts_spring_spec_envelope(self):
        # 与 backend AnalysisService.specJson 一致：{mode, goal, variables, typeOverrides, options:{...}}
        spec = {
            "mode": "explicit",
            "goal": "性别对成绩的差异",
            "variables": {"group": "性别", "dv": "成绩"},
            "typeOverrides": {"建议": "text"},
            "options": {"alpha": 0.05, "includeInterpretation": True},
        }
        response = self.client.post(
            "/internal/analysis/run",
            files=self._files(),
            data={"options": json.dumps(spec, ensure_ascii=False)},
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 200, response.text[:800])
        document = response.json()
        self.assertEqual(len(document["results"]), 1)
        self.assertEqual(document["results"][0]["method"], "independent_t_test")
        self.assertEqual(document["report"]["title"], "性别对成绩的差异")
        self.assertEqual(document["meta"]["options"]["alpha"], 0.05)
        self.assertTrue(document["meta"]["options"]["includeInterpretation"])
        self.assertEqual(document["meta"]["options"].get("mode"), "explicit")

    def test_run_accepts_plan_alias(self):
        spec = {
            "mode": "explicit",
            "plan": [{"method": "descriptives", "numeric": ["成绩"], "categorical": ["性别"]}],
        }
        response = self.client.post(
            "/internal/analysis/run",
            files=self._files(),
            data={"options": json.dumps(spec, ensure_ascii=False)},
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 200, response.text[:800])
        document = response.json()
        self.assertEqual(len(document["results"]), 1)
        self.assertEqual(document["plan"]["items"][0]["method"], "descriptives")
        self.assertEqual(document["plan"]["source"], "explicit")

    def test_run_maps_items_to_scales(self):
        spec = {"mode": "auto", "variables": {"items": ["Q1", "Q2", "Q3", "Q4"]}}
        response = self.client.post(
            "/internal/analysis/run",
            files=self._files(),
            data={"options": json.dumps(spec, ensure_ascii=False)},
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 200, response.text[:800])
        methods = {result["method"] for result in response.json()["results"]}
        self.assertIn("reliability", methods)
        self.assertIn("kmo_bartlett", methods)

    def test_run_rejects_invalid_mode(self):
        response = self.client.post(
            "/internal/analysis/run",
            files=self._files(),
            data={"options": json.dumps({"mode": "manual"})},
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 422)

    def test_run_endpoint_maps_variable_roles(self):
        options = {"mode": "auto", "variables": {"group": "性别", "dv": "成绩"}}
        response = self.client.post(
            "/internal/analysis/run",
            files=self._files(),
            data={"options": json.dumps(options, ensure_ascii=False)},
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 200, response.text[:800])
        document = response.json()
        self.assertEqual(len(document["results"]), 1)
        self.assertEqual(document["results"][0]["method"], "independent_t_test")

    def test_run_endpoint_errors(self):
        bad_json = self.client.post(
            "/internal/analysis/run",
            files=self._files(),
            data={"options": "{bad json"},
            headers=self.headers,
        )
        self.assertEqual(bad_json.status_code, 422)
        unsupported = self.client.post(
            "/internal/analysis/profile",
            files={"file": ("sample.txt", b"hello", "text/plain")},
            data={"options": "{}"},
            headers=self.headers,
        )
        self.assertEqual(unsupported.status_code, 422)
        explicit_without_plan = self.client.post(
            "/internal/analysis/run",
            files=self._files(),
            data={"options": json.dumps({"mode": "explicit"})},
            headers=self.headers,
        )
        self.assertEqual(explicit_without_plan.status_code, 422)
        empty = self.client.post(
            "/internal/analysis/profile",
            files={"file": ("empty.csv", b"", "text/csv")},
            headers=self.headers,
        )
        self.assertEqual(empty.status_code, 422)

    def test_upload_size_limit_env(self):
        previous = os.environ.get("AI_ANALYSIS_MAX_BYTES")
        os.environ["AI_ANALYSIS_MAX_BYTES"] = "100"
        try:
            response = self.client.post(
                "/internal/analysis/profile", files=self._files(), headers=self.headers
            )
        finally:
            if previous is None:
                os.environ.pop("AI_ANALYSIS_MAX_BYTES", None)
            else:
                os.environ["AI_ANALYSIS_MAX_BYTES"] = previous
        self.assertEqual(response.status_code, 413)

    def test_report_endpoint_returns_docx_bytes(self):
        response = self.client.post(
            "/internal/analysis/report", json={"document": self.document}, headers=self.headers
        )
        self.assertEqual(response.status_code, 200, response.text[:500])
        self.assertEqual(response.headers["content-type"], DOCX_MEDIA_TYPE)
        self.assertTrue(response.content.startswith(b"PK"))
        from docx import Document

        docx = Document(io.BytesIO(response.content))
        self.assertEqual(len(docx.tables), 26)
        self.assertIn("一、数据概况", [paragraph.text for paragraph in docx.paragraphs])

    def test_report_endpoint_rejects_invalid_document(self):
        self.assertEqual(
            self.client.post("/internal/analysis/report", json={}, headers=self.headers).status_code, 422
        )
        self.assertEqual(
            self.client.post(
                "/internal/analysis/report", json={"document": "not-a-document"}, headers=self.headers
            ).status_code,
            422,
        )

    def test_methods_endpoint(self):
        response = self.client.get("/internal/analysis/methods", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertGreaterEqual(len(payload["methods"]), 10)
        for item in payload["methods"]:
            self.assertTrue(item["method"])
            self.assertTrue(item["label"])
            self.assertTrue(item["description"])


if __name__ == "__main__":
    unittest.main()
