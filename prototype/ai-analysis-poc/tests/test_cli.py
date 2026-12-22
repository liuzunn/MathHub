from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import json
import os
import subprocess
import sys
import tempfile
import unittest

from docx import Document


class CliTest(unittest.TestCase):
    def _run(self, arguments, out_dir):
        environment = dict(os.environ)
        environment["PYTHONIOENCODING"] = "utf-8"
        return subprocess.run(
            [sys.executable, "-m", "analysis", *arguments],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=environment,
            timeout=180,
        )

    def test_demo_command(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "tests") as directory:
            completed = self._run(["demo", "--out-dir", directory], directory)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            json_path = Path(directory) / "sample-result.json"
            docx_path = Path(directory) / "sample-report.docx"
            self.assertTrue(json_path.exists())
            self.assertTrue(docx_path.exists())
            document = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertEqual(document["schema_version"], "mathhub.analysis.result/1.0")
            self.assertEqual(len(document["results"]), 13)
            self.assertEqual(len(document["dataset"]["variables"]), 21)
            docx = Document(str(docx_path))
            self.assertEqual(len(docx.tables), 26)
            self.assertIn("一、数据概况", [paragraph.text for paragraph in docx.paragraphs])

    def test_run_command_with_options_file(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "tests") as directory:
            json_path = Path(directory) / "result.json"
            docx_path = Path(directory) / "report.docx"
            completed = self._run([
                "run",
                "--input", "data/sample_questionnaire.csv",
                "--options", "examples/options-demo.json",
                "--out", str(docx_path),
                "--json", str(json_path),
            ], directory)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertTrue(json_path.exists())
            self.assertTrue(docx_path.exists())
            document = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertEqual(document["plan"]["source"], "explicit")
            self.assertGreater(document["dataset"]["n_rows"], 100)

    def test_missing_input_returns_error_code(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "tests") as directory:
            completed = self._run(["run", "--input", "does-not-exist.csv", "--json",
                                   str(Path(directory) / "x.json")], directory)
            self.assertEqual(completed.returncode, 2)
            self.assertIn("错误", completed.stderr)


if __name__ == "__main__":
    unittest.main()
