"""AI 解读（narrative）单元测试：mock Ollama，不访问真实网络。

覆盖批 B §1.1 验收点：
1. 成功：mock Ollama 返回合规解读，数字回查通过，附固定免责声明，model 非空；
2. 数字回查失败：解读含输入外数字 → interpretation=None + "number_backcheck_failed"；
3. Ollama 不可用/超时 → 降级为 None + interpretation_error，绝不抛异常；
4. AI_ANALYSIS_INTERPRET=0 禁用开关 → 不发起任何 HTTP 请求；
5. 空输出 → 降级；
6. 数字归一化：千分位、百分号、负号、尾零、范围与编号；
7. prompt 紧凑、不含原始行/statistics，长文本截断。

本模块只依赖标准库与 app.analysis.narrative（仅标准库），parser-only 环境可运行。
"""
from __future__ import annotations

import json
import os
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.analysis import narrative  # noqa: E402

_ENV_KEYS = ("AI_ANALYSIS_INTERPRET", "OLLAMA_BASE_URL", "OLLAMA_CHAT_MODEL")

# 合成的 POC result 文档：只保留 narrative 关心的字段，并故意放入 statistics/tables，
# 用于验证提示词不会携带全量统计明细或原始数据。
SAMPLE_DOCUMENT = {
    "schema_version": "mathhub.analysis.result/1.0",
    "summary": {
        "title": "大学生学习动机与成绩分析",
        "n_analyses": 2,
        "n_tables": 2,
        "significant_findings": [
            "独立样本 t 检验：性别与成绩差异显著（t(174)=-4.548，p<0.001）。",
            "成绩与学习动机得分显著相关（r=0.709，p<0.001）。",
        ],
    },
    "dataset": {"n_rows": 176, "n_columns": 21, "missing_rate": 0.0523},
    "results": [
        {
            "method_label": "独立样本 t 检验",
            "title": "性别与成绩的差异",
            "conclusion": "独立样本 t 检验显示，女组均值较男组高 5.095（t(174)=-4.548，p<0.001）。",
            "assumption_note": "Levene 检验提示方差齐性成立。",
            "warnings": [],
            "statistics": {"t": -4.548, "df": 174.0, "p": 0.00001},
            "tables": [{"columns": ["组别", "M"], "rows": [["男", "72.27"], ["女", "77.365"]]}],
        },
        {
            "method_label": "相关分析",
            "title": "成绩与学习动机得分的相关",
            "conclusion": "成绩与学习动机得分呈显著正相关（r=0.709，p<0.001）。",
            "assumption_note": "",
            "warnings": ["相关不等于因果，横断面数据无法排除混淆变量。"],
            "statistics": {"pearson_r": 0.709},
        },
    ],
}

# 所有数字均来自上面的输入：176 / 2 / 5.23% / 5.095 / t(174) / -4.548 / 0.001 / 0.709
GOOD_INTERPRETATION = (
    "本次分析有效样本 N=176，共完成 2 项分析，整体缺失率约为 5.23%。\n\n"
    "独立样本 t 检验显示，女组平均成绩高于男组，均值差为 5.095"
    "（t(174)=-4.548，p<0.001），差异有统计学意义。\n\n"
    "相关分析显示，成绩与学习动机得分的相关系数为 r=0.709（p<0.001）；"
    "相关不等于因果，横断面数据不能据此推断因果。"
)


class _FakeResponse:
    """最小 urllib response 替身（context manager + read）。"""

    def __init__(self, body):
        self._body = json.dumps(body, ensure_ascii=False).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class NarrativeTest(unittest.TestCase):
    def setUp(self):
        self._env = {key: os.environ.get(key) for key in _ENV_KEYS}
        for key in _ENV_KEYS:
            os.environ.pop(key, None)

    def tearDown(self):
        for key, value in self._env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    # -- helpers ---------------------------------------------------------
    def _patch_ollama(self, content=None, *, model="mock-model", side_effect=None):
        if side_effect is not None:
            return mock.patch(
                "app.analysis.narrative.urllib.request.urlopen", side_effect=side_effect
            )
        response = _FakeResponse({"model": model, "message": {"role": "assistant", "content": content}})
        return mock.patch("app.analysis.narrative.urllib.request.urlopen", return_value=response)

    @staticmethod
    def _request_payload(mocked):
        request = mocked.call_args.args[0]
        return json.loads(request.data.decode("utf-8"))

    # -- 1. 成功 ---------------------------------------------------------
    def test_success_with_mocked_ollama(self):
        os.environ["OLLAMA_BASE_URL"] = "http://127.0.0.1:19999/"
        os.environ["OLLAMA_CHAT_MODEL"] = "qwen-test"
        with self._patch_ollama(GOOD_INTERPRETATION, model="mock-model") as mocked:
            outcome = narrative.generate_interpretation(SAMPLE_DOCUMENT)

        self.assertIsNone(outcome["interpretation_error"])
        self.assertEqual(outcome["model"], "mock-model")
        interpretation = outcome["interpretation"]
        self.assertIsNotNone(interpretation)
        self.assertTrue(interpretation.endswith(narrative.DISCLAIMER))
        self.assertEqual(interpretation.count(narrative.DISCLAIMER), 1)
        self.assertIn("女组平均成绩高于男组", interpretation)

        # 请求体/messages 校验：模型名、超时、系统提示约束、紧凑 JSON
        payload = self._request_payload(mocked)
        self.assertEqual(payload["model"], "qwen-test")
        self.assertFalse(payload["stream"])
        self.assertEqual(payload["messages"][0]["role"], "system")
        system_prompt = payload["messages"][0]["content"]
        for keyword in ("简体中文", "不得计算", "不得因果化", "不得编造文献", "3–6 段", narrative.DISCLAIMER):
            self.assertIn(keyword, system_prompt)
        user_prompt = payload["messages"][1]["content"]
        self.assertIn('"n_rows":176', user_prompt)
        self.assertNotIn("72.27", user_prompt)  # 原始表格行不得进入 prompt
        self.assertNotIn("statistics", user_prompt)  # 不传全量统计明细
        self.assertEqual(mocked.call_args.kwargs["timeout"], narrative.TIMEOUT_SECONDS)

    def test_default_model_and_base_url(self):
        with self._patch_ollama(GOOD_INTERPRETATION) as mocked:
            narrative.generate_interpretation(SAMPLE_DOCUMENT)
        self.assertEqual(self._request_payload(mocked)["model"], "qwen2.5:7b")
        self.assertEqual(
            mocked.call_args.args[0].full_url, "http://127.0.0.1:11434/api/chat"
        )

    def test_model_supplied_disclaimer_not_duplicated(self):
        content = GOOD_INTERPRETATION + "\n\n" + narrative.DISCLAIMER
        with self._patch_ollama(content):
            outcome = narrative.generate_interpretation(SAMPLE_DOCUMENT)
        self.assertIsNone(outcome["interpretation_error"])
        self.assertEqual(outcome["interpretation"].count(narrative.DISCLAIMER), 1)

    # -- 2. 数字回查失败 -------------------------------------------------
    def test_number_backcheck_failure_discards_interpretation(self):
        content = "本次分析发现成绩显著提升了 32.5%，建议继续扩大样本。"
        with self._patch_ollama(content):
            outcome = narrative.generate_interpretation(SAMPLE_DOCUMENT)
        self.assertIsNone(outcome["interpretation"])
        self.assertEqual(outcome["interpretation_error"], "number_backcheck_failed")
        self.assertIsNone(outcome["model"])

    # -- 3. Ollama 异常 --------------------------------------------------
    def test_ollama_unavailable_and_timeout_degrade(self):
        cases = [
            (urllib.error.URLError(ConnectionRefusedError("connection refused")), "ollama_unavailable"),
            (urllib.error.URLError(TimeoutError("timed out")), "ollama_timeout"),
            (TimeoutError("timed out"), "ollama_timeout"),
        ]
        for side_effect, expected in cases:
            with self.subTest(expected=expected):
                with self._patch_ollama(side_effect=side_effect):
                    outcome = narrative.generate_interpretation(SAMPLE_DOCUMENT)
                self.assertIsNone(outcome["interpretation"])
                self.assertEqual(outcome["interpretation_error"], expected)
                self.assertIsNone(outcome["model"])

    def test_invalid_response_degrades(self):
        with mock.patch(
            "app.analysis.narrative.urllib.request.urlopen",
            return_value=_FakeResponse("not-a-dict"),
        ):
            outcome = narrative.generate_interpretation(SAMPLE_DOCUMENT)
        self.assertIsNone(outcome["interpretation"])
        self.assertEqual(outcome["interpretation_error"], "ollama_invalid_response")
        self.assertIsNone(outcome["model"])

    # -- 4. 禁用开关 -----------------------------------------------------
    def test_disabled_switch_skips_ollama(self):
        os.environ["AI_ANALYSIS_INTERPRET"] = "0"
        with mock.patch("app.analysis.narrative.urllib.request.urlopen") as mocked:
            outcome = narrative.generate_interpretation(SAMPLE_DOCUMENT)
            document = dict(SAMPLE_DOCUMENT)
            appended = narrative.append_interpretation(document)
        mocked.assert_not_called()
        self.assertEqual(
            outcome,
            {"interpretation": None, "interpretation_error": "interpretation_disabled", "model": None},
        )
        self.assertIsNone(appended["interpretation"])
        self.assertIsNone(appended["interpretation_error"])
        self.assertIsNone(appended["model"])

    # -- 5. 空输出 -------------------------------------------------------
    def test_empty_output_degrades(self):
        with self._patch_ollama("   \n\t  "):
            outcome = narrative.generate_interpretation(SAMPLE_DOCUMENT)
        self.assertIsNone(outcome["interpretation"])
        self.assertEqual(outcome["interpretation_error"], "empty_output")
        self.assertIsNone(outcome["model"])

    # -- 6. 数字归一化 ---------------------------------------------------
    def test_number_normalization(self):
        payload = narrative.build_narrative_input(SAMPLE_DOCUMENT)
        allowed = narrative.allowed_numbers(payload)
        # 数值叶子 + 文本中的数字都应进入白名单
        for expected in ("176", "2", "21", "0.0523", "5.23", "5.095", "174", "-4.548", "0.001", "0.709"):
            self.assertIn(expected, allowed)
        self.assertEqual(
            narrative.verify_numbers("N=176，缺失率 5.23%，均值差 5.095，t(174)=-4.548。", payload),
            [],
        )
        # 尾零与整数等价：输入 176，输出 176.0 合法
        self.assertEqual(narrative.verify_numbers("N=176.0", payload), [])
        # 输入外的数字必须被拦截
        self.assertEqual(narrative.find_unmatched_numbers("提升了 48.3%", allowed), ["48.3"])
        # 范围 3-6 不应被解析成负数；千分位/负号/全角数字可归一
        self.assertEqual(narrative.verify_numbers("共 3-6 段", {"a": 3, "b": 6}), [])
        self.assertEqual(
            narrative.verify_numbers("共 1,234.5 人，偏差 −4.37", {"n": 1234.5, "m": -4.37}),
            [],
        )
        self.assertEqual(narrative.verify_numbers("１２３ 人", {"n": 123}), [])
        # 编号（Q1）不产生数字 token
        self.assertEqual(narrative.extract_number_tokens("Q1 与 Q2"), [])

    # -- 7. prompt 紧凑与截断 --------------------------------------------
    def test_prompt_is_compact_and_truncated(self):
        payload = narrative.build_narrative_input(SAMPLE_DOCUMENT)
        self.assertEqual(set(payload), {"summary", "dataset", "results"})
        self.assertEqual(set(payload["summary"]), {"title", "n_analyses", "n_tables", "significant_findings"})
        self.assertEqual(set(payload["dataset"]), {"n_rows", "n_columns", "missing_rate", "missing_rate_percent"})
        self.assertEqual(
            set(payload["results"][0]),
            {"method_label", "title", "conclusion", "assumption_note", "warnings"},
        )
        long_document = {
            "summary": {"significant_findings": ["结论" * 500]},
            "results": [{"conclusion": "长" * 1000, "warnings": ["警告" * 300]}],
        }
        clipped = narrative.build_narrative_input(long_document)
        self.assertEqual(len(clipped["results"][0]["conclusion"]), narrative.MAX_FIELD_CHARS)
        self.assertEqual(len(clipped["results"][0]["warnings"][0]), 200)
        self.assertLessEqual(len(narrative.build_messages(clipped)[1]["content"]), 4000)


if __name__ == "__main__":
    unittest.main()
