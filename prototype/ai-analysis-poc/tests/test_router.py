from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import base64
import io
import json
import os
import subprocess
import sys
import unittest

os.environ.setdefault("AI_INTERNAL_KEY", "test-internal-key")
try:
    from docx import Document
    from fastapi.testclient import TestClient
    from server import app
except Exception:  # pragma: no cover - 未安装 FastAPI 依赖时跳过
    Document = None
    TestClient = None
    app = None


class RouterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if TestClient is None:
            raise unittest.SkipTest("FastAPI/httpx 未安装，跳过路由测试")
        cls.sample = (ROOT / "data" / "sample_questionnaire.csv").read_bytes()
        cls.client = TestClient(app)
        cls.headers = {"X-MathHub-Internal-Key": "test-internal-key"}

    def test_requires_internal_key(self):
        response = self.client.post(
            "/internal/analysis/profile",
            files={"file": ("sample.csv", self.sample, "text/csv")},
        )
        self.assertEqual(response.status_code, 401)

    def test_profile_endpoint(self):
        response = self.client.post(
            "/internal/analysis/profile",
            files={"file": ("sample.csv", self.sample, "text/csv")},
            data={"options": json.dumps({"scales": [{"name": "动机", "items": ["Q1", "Q2"]}]})},
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["dataset"]["n_rows"], 176)
        self.assertEqual(payload["source"]["sha256"],
                         __import__("hashlib").sha256(self.sample).hexdigest())
        self.assertEqual(payload["dataset"]["variables"][0]["name"], "编号")

    def test_run_endpoint_with_report(self):
        options = {
            "scales": [{"name": "学习动机", "items": ["Q1", "Q2", "Q3", "Q4"]}],
            "analyses": [
                {"method": "descriptives", "numeric": ["成绩"], "categorical": ["性别"]},
                {"method": "independent_t_test", "group": "性别", "outcome": "成绩"},
            ],
            "render_docx": True,
        }
        response = self.client.post(
            "/internal/analysis/run",
            files={"file": ("sample.csv", self.sample, "text/csv")},
            data={"options": json.dumps(options, ensure_ascii=False)},
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["status"], "ok")
        result = payload["result"]
        self.assertEqual(len(result["results"]), 2)
        self.assertEqual(result["results"][1]["statistics"]["used"], "student")
        report = payload["report"]
        self.assertEqual(report["encoding"], "base64")
        docx_bytes = base64.b64decode(report["content_base64"])
        docx = Document(io.BytesIO(docx_bytes))
        self.assertGreaterEqual(len(docx.tables), 3)

    def test_bad_options_and_file(self):
        response = self.client.post(
            "/internal/analysis/run",
            files={"file": ("sample.csv", self.sample, "text/csv")},
            data={"options": "{bad json"},
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 422)
        response = self.client.post(
            "/internal/analysis/profile",
            files={"file": ("sample.txt", b"hello", "text/plain")},
            data={"options": "{}"},
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 422)

    def test_methods_endpoint(self):
        response = self.client.get("/internal/analysis/methods", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertGreaterEqual(len(response.json()["methods"]), 10)

    def test_parser_only_import_is_lazy(self):
        """模拟 ai-service parser-only 场景：导入 app/main 不应拉起 numpy/pandas。"""
        code = (
            "import sys; import server; "
            "bad=[m for m in ('numpy','pandas','openpyxl','docx') if m in sys.modules]; "
            "print('bad=', bad); "
            "raise SystemExit(1 if bad else 0)"
        )
        completed = subprocess.run(
            [sys.executable, "-c", code],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)


if __name__ == "__main__":
    unittest.main()
