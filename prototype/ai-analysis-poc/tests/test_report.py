from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import io
import tempfile
import zipfile

from docx import Document

from analysis.data_loader import load_path
from analysis.demo import demo_options
from analysis.engine import run_analysis
from analysis.report import build_report, build_report_bytes


class DummyProvider:
    def conclusion(self, result):
        return "【LLM 占位结论】" + str(result.get("title") or "")


class ReportGenerationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.loaded = load_path(ROOT / "data" / "sample_questionnaire.csv")
        cls.document = run_analysis(cls.loaded.frame, demo_options(),
                                    source={**cls.loaded.source, "warnings": cls.loaded.warnings})
        cls.report_bytes = build_report_bytes(cls.document)
        cls.docx = Document(io.BytesIO(cls.report_bytes))

    def test_docx_opens_and_has_content(self):
        self.assertGreater(len(self.report_bytes), 10000)
        self.assertEqual(len(self.docx.tables), 26)
        texts = [paragraph.text for paragraph in self.docx.paragraphs]
        self.assertIn("一、数据概况", texts)
        self.assertIn("三、分析结果", texts)
        self.assertIn("附录 A 变量字典", texts)
        self.assertIn("附录 B 可复现信息", texts)
        self.assertTrue(any("大学生学习动机" in text for text in texts))

    def test_three_line_tables(self):
        with zipfile.ZipFile(io.BytesIO(self.report_bytes)) as archive:
            document_xml = archive.read("word/document.xml").decode("utf-8")
            styles_xml = archive.read("word/styles.xml").decode("utf-8")
        self.assertGreaterEqual(document_xml.count("<w:tblBorders>"), 26)
        self.assertIn('<w:top w:val="single" w:sz="12"', document_xml)
        self.assertIn('<w:insideV w:val="none"', document_xml)
        self.assertIn('<w:tblHeader w:val="true"/>', document_xml)
        # 中文字体 eastAsia=宋体，西文 Times New Roman
        self.assertIn('w:eastAsia="宋体"', document_xml)
        self.assertIn('w:eastAsia="宋体"', styles_xml)
        self.assertIn("Times New Roman", styles_xml)

    def test_caption_and_note_and_stars(self):
        texts = [paragraph.text for paragraph in self.docx.paragraphs]
        captions = [text for text in texts if text.startswith("表 ")]
        notes = [text for text in texts if text.startswith("注：")]
        self.assertGreaterEqual(len(captions), 26)
        self.assertIn("表 1  连续变量描述统计", captions)
        self.assertTrue(any("***" in note for note in notes))
        starred_cells = [
            cell.text for table in self.docx.tables for row in table.rows for cell in row.cells if "***" in cell.text
        ]
        self.assertTrue(starred_cells)

    def test_reproducibility_appendix(self):
        all_text = "\n".join(paragraph.text for paragraph in self.docx.paragraphs)
        tables_text = "\n".join(cell.text for table in self.docx.tables for row in table.rows for cell in row.cells)
        sha256 = self.document["reproducibility"]["input_sha256"]
        self.assertIn("SHA-256", tables_text)
        self.assertIn(sha256, tables_text)
        self.assertIn("复现命令", all_text + "\n" + tables_text)

    def test_llm_provider_hook(self):
        report_bytes = build_report_bytes(self.document, provider=DummyProvider())
        docx = Document(io.BytesIO(report_bytes))
        texts = [paragraph.text for paragraph in docx.paragraphs]
        self.assertTrue(any("【LLM 占位结论】" in text for text in texts))

    def test_save_to_disk(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "tests") as directory:
            path = Path(directory) / "report.docx"
            saved = build_report(self.document, path)
            self.assertTrue(saved.exists())
            self.assertGreater(saved.stat().st_size, 10000)
            reopened = Document(str(saved))
            self.assertEqual(len(reopened.tables), 26)
            self.assertEqual(reopened.core_properties.title, self.document["report"]["title"])


if __name__ == "__main__":
    unittest.main()
