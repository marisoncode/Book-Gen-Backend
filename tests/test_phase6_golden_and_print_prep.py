from pathlib import Path
import sys
from unittest.mock import MagicMock, patch

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.schemas.book import BlockType, BookConfig, BookProject, ContentBlock, PageData, PageType
from app.services.export.pdf_exporter import convert_pdf_to_cmyk_pdfx, export_book_to_pdf
from app.services.rendering.html_book_renderer import render_page_html
from app.services.storage.json_storage import LocalJsonProjectStorage
from scripts.run_golden_eval import GOLDEN_DIR, format_metrics_table


def test_golden_fixtures_count():
    fixtures = list(GOLDEN_DIR.glob("*.json"))
    assert 5 <= len(fixtures) <= 10


def test_bleed_3mm_crop_marks_and_pdf_dimensions(tmp_path):
    storage = LocalJsonProjectStorage(tmp_path)
    book = BookProject(
        book_id="bleed_test",
        config=BookConfig(title="Bleed Test", subject="Science", grade="Grade 3", language="English"),
    )
    storage.create_book(book)
    page = PageData(
        page_id="p1",
        book_id=book.book_id,
        page_number=1,
        page_type=PageType.EXPLANATION,
        template_id="lesson",
        title="Bleed Page",
        blocks=[ContentBlock(block_id="b1", block_type=BlockType.PARAGRAPH, slot="main", text="Testing 3mm bleed and crop marks.")],
    )
    storage.save_page(page)

    html_out = render_page_html(book, page, bleed_mm=3.0, crop_marks=True)
    assert "size: 216mm 303mm;" in html_out
    assert "display: block;" in html_out

    pdf_path = export_book_to_pdf(storage, book.book_id, bleed_mm=3.0, crop_marks=True)
    assert pdf_path.exists()
    doc = pymupdf.open(str(pdf_path))
    try:
        rect = doc[0].rect
        w_mm = rect.width * 25.4 / 72.0
        h_mm = rect.height * 25.4 / 72.0
        assert 215.0 <= w_mm <= 217.0
        assert 302.0 <= h_mm <= 304.0
    finally:
        doc.close()


def test_ghostscript_cmyk_pdfx_command_and_metrics_table(tmp_path):
    src = tmp_path / "in.pdf"
    out = tmp_path / "out_cmyk.pdf"
    src.write_bytes(b"%PDF-1.4\n")

    def _fake_run(cmd, capture_output=True, text=True, check=False):
        out.write_bytes(b"%PDF-1.4 CMYK\n")
        m = MagicMock()
        m.returncode = 0
        m.stderr = ""
        return m

    with patch("app.services.export.pdf_exporter.find_ghostscript_binary", return_value="gswin64c.exe"):
        with patch("app.services.export.pdf_exporter.subprocess.run", side_effect=_fake_run) as mock_run:
            res = convert_pdf_to_cmyk_pdfx(src, out)
            assert res == out
            cmd = mock_run.call_args[0][0]
            assert "-dPDFX" in cmd
            assert "-sColorConversionStrategy=CMYK" in cmd
            assert "-dProcessColorModel=/DeviceCMYK" in cmd

    tbl = format_metrics_table(
        [{"fixture": "g1", "pages": 4, "overflow_count": 0, "blank_page_ratio": 0.12, "qa_failures": 0, "vision_score": "N/A"}]
    )
    assert "| g1 | 4 | 0 | 12.0% | 0 | N/A |" in tbl
