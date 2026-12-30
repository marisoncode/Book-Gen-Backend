import sys
from pathlib import Path
from pypdf import PdfReader
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.schemas.book import BookConfig, BookProject
from app.services.book.script_parser import parse_structured_50_page_script
from app.services.design.design_settings import resolve_design_settings
from app.services.rendering.storybook_renderer import render_script_book_html


SCRIPT_PDF = Path(
    r"C:\Users\maris\.gemini\antigravity\brain\d0f41f54-a53b-45df-b0e6-c886fd8af85d\.user_uploaded\media_1797402150503_83960cfe.pdf"
)


def test_nursery_pdf_export_respects_script_specs(tmp_path: Path):
    reader = PdfReader(str(SCRIPT_PDF))
    script_text = "\n".join(p.extract_text() or "" for p in reader.pages)

    parsed = parse_structured_50_page_script(script_text)
    # Default Studio settings (A4, 11pt body_font_size) must NOT override script specs
    book = BookProject(book_id="test_nursery", config=BookConfig(title="Little Stars Story Book"))
    settings = resolve_design_settings(book, parsed)
    html = render_script_book_html(parsed, settings=settings, book=book)

    assert "fb-panel" in html
    assert "fb-banner" in html
    assert "font-size:11pt" in html
    assert "font-size:24pt" in html

    html_path = tmp_path / "nursery.html"
    pdf_path = tmp_path / "nursery.pdf"
    html_path.write_text(html, encoding="utf-8")

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        pg = browser.new_page()
        pg.goto(html_path.resolve().as_uri(), wait_until="networkidle")
        pg.evaluate("() => document.fonts.ready")
        pg.pdf(path=str(pdf_path), prefer_css_page_size=True, print_background=True)
        browser.close()

    out = PdfReader(str(pdf_path))
    assert len(out.pages) == 50
    box = out.pages[0].mediabox
    assert round(float(box.width)) == 612
    assert round(float(box.height)) == 612
