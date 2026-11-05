import io
import unittest

from docx import Document
from pptx import Presentation
from pypdf import PdfWriter

from app.main import chunk_blocks, extract_blocks


class ParserLocatorTests(unittest.TestCase):
    def test_pdf_keeps_one_based_page_locator(self):
        writer = PdfWriter()
        writer.add_blank_page(width=300, height=300)
        writer.add_blank_page(width=300, height=300)
        data = io.BytesIO()
        writer.write(data)
        blocks = extract_blocks(data.getvalue(), "pdf")
        self.assertEqual([b["locator_value"] for b in blocks], ["1", "2"])
        self.assertTrue(all(b["locator_type"] == "page" for b in blocks))

    def test_docx_preserves_paragraph_numbers(self):
        doc = Document()
        doc.add_paragraph("First paragraph")
        doc.add_paragraph("Second paragraph")
        data = io.BytesIO()
        doc.save(data)
        blocks = extract_blocks(data.getvalue(), "docx")
        self.assertEqual(blocks[1]["locator_value"], "2")
        self.assertEqual(blocks[1]["text"], "Second paragraph")

    def test_pptx_preserves_slide_numbers_and_chunk_locator(self):
        deck = Presentation()
        slide = deck.slides.add_slide(deck.slide_layouts[5])
        slide.shapes.add_textbox(0, 0, 1000, 400).text = "Model result"
        data = io.BytesIO()
        deck.save(data)
        blocks = extract_blocks(data.getvalue(), "pptx")
        chunks = chunk_blocks(42, blocks)
        self.assertEqual(chunks[0]["locator_type"], "slide")
        self.assertEqual(chunks[0]["locator_value"], "1")
        self.assertEqual(chunks[0]["resource_id"], "42")


if __name__ == "__main__":
    unittest.main()
