"""Word 报告生成测试：移植 prototype/ai-analysis-poc/tests/test_report.py。

模块顶层只 import 标准库；numpy/pandas/openpyxl/python-docx 依赖在
setUpClass 内惰性 import，并用 @unittest.skipUnless 守卫，保证 parser-only
环境收集测试时自动 skip。
"""
from __future__ import annotations

import importlib.util
import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SAMPLE_CSV = ROOT / "tests" / "data" / "sample_questionnaire.csv"

HAVE_DEPS = (
    all(importlib.util.find_spec(module) is not None for module in ("numpy", "pandas", "openpyxl"))
    and importlib.util.find_spec("docx") is not None
)


class DummyProvider:
    """报告结论注入钩子：验证 build_report_bytes(provider=...) 可替换结论文字。"""

    def conclusion(self, result):
        return "【LLM 占位结论】" + str(result.get("title") or "")


@unittest.skipUnless(HAVE_DEPS, "需要 numpy/pandas/openpyxl/python-docx 报告依赖")
class ReportGenerationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from docx import Document

        from app.analysis.data_loader import load_path
        from app.analysis.demo import demo_options
        from app.analysis.engine import run_analysis
        from app.analysis.report import build_report_bytes

        cls.loaded = load_path(SAMPLE_CSV)
        cls.document = run_analysis(
            cls.loaded.frame,
            demo_options(),
            source={**cls.loaded.source, "warnings": cls.loaded.warnings},
        )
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
        tables_text = "\n".join(
            cell.text for table in self.docx.tables for row in table.rows for cell in row.cells
        )
        sha256 = self.document["reproducibility"]["input_sha256"]
        self.assertIn("SHA-256", tables_text)
        self.assertIn(sha256, tables_text)
        self.assertIn("复现命令", all_text + "\n" + tables_text)

    def test_llm_provider_hook(self):
        from docx import Document

        from app.analysis.report import build_report_bytes

        report_bytes = build_report_bytes(self.document, provider=DummyProvider())
        docx = Document(io.BytesIO(report_bytes))
        texts = [paragraph.text for paragraph in docx.paragraphs]
        self.assertTrue(any("【LLM 占位结论】" in text for text in texts))

    def test_no_ai_interpretation_section_without_interpretation(self):
        """批 B §1.2：无 interpretation 时报告与批 A 完全一致（不出现 AI 段）。"""
        texts = [paragraph.text for paragraph in self.docx.paragraphs]
        self.assertFalse(any("AI 解读" in text for text in texts))
        self.assertIn("四、结论与建议", texts)
        self.assertIn("五、研究局限", texts)

        from docx import Document

        from app.analysis.report import build_report_bytes

        blank = dict(self.document)
        blank["interpretation"] = "   \n  "
        docx = Document(io.BytesIO(build_report_bytes(blank)))
        self.assertFalse(any("AI 解读" in paragraph.text for paragraph in docx.paragraphs))
        self.assertEqual(len(docx.tables), len(self.docx.tables))

    def test_ai_interpretation_section_before_conclusion(self):
        """批 B §1.2：含 interpretation 时在「结论」前插入 AI 段，统计表/表注/数值不变。"""
        from docx import Document

        from app.analysis.report import build_report_bytes

        document = dict(self.document)
        document["interpretation"] = (
            "第一段：本次分析有效样本 N=176，共 2 项主要发现。\n\n"
            "第二段：相关分析提示变量间存在关联，但相关不等于因果。\n\n"
            "以上解读由 AI 生成，仅供参考，需人工核对"
        )
        docx = Document(io.BytesIO(build_report_bytes(document)))
        texts = [paragraph.text for paragraph in docx.paragraphs]

        self.assertIn("四、AI 解读（仅供参考，需人工核对）", texts)
        self.assertIn("五、结论与建议", texts)
        self.assertIn("六、研究局限", texts)
        self.assertLess(
            texts.index("四、AI 解读（仅供参考，需人工核对）"),
            texts.index("五、结论与建议"),
        )
        self.assertTrue(any("本次分析有效样本 N=176" in text for text in texts))
        self.assertTrue(any("以上解读由 AI 生成，仅供参考，需人工核对" in text for text in texts))

        # 统计表数量、表注与全部单元格数值必须与无解读版本完全一致
        self.assertEqual(len(docx.tables), len(self.docx.tables))
        original_cells = [
            [cell.text for row in table.rows for cell in row.cells] for table in self.docx.tables
        ]
        enriched_cells = [
            [cell.text for row in table.rows for cell in row.cells] for table in docx.tables
        ]
        self.assertEqual(enriched_cells, original_cells)
        self.assertIn("表 1  连续变量描述统计", texts)
        self.assertTrue(any(text.startswith("注：") for text in texts))

    def test_save_to_disk(self):
        from docx import Document

        from app.analysis.report import build_report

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
