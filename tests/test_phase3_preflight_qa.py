import base64
from io import BytesIO
from pathlib import Path
import sys

from fastapi.testclient import TestClient
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.dependencies import get_storage
from app.main import app
from app.schemas.book import (
    BlockType,
    BookConfig,
    BookProject,
    ContentBlock,
    PageData,
    PageType,
)
from app.services.qa.preflight import compute_contrast_ratio, run_preflight_qa
from app.services.rendering.html_book_renderer import render_page_html


def _make_book(book_id: str = "qa_test_book") -> BookProject:
    return BookProject(
        book_id=book_id,
        config=BookConfig(
            title="QA Test Book",
            subject="Science",
            grade="Grade 4",
            language="English",
            theme_id="nature_workbook",
        ),
    )


def test_contrast_and_print_css_rules():
    assert compute_contrast_ratio("#000000", "#FFFFFF") == 21.0
    assert compute_contrast_ratio("#CBD5E1", "#FFFFFF") < 2.0

    book = _make_book()
    page = PageData(
        page_id="p1",
        book_id=book.book_id,
        page_number=1,
        page_type=PageType.EXPLANATION,
        template_id="lesson",
        title="Plants",
        blocks=[
            ContentBlock(block_id="b1", block_type=BlockType.PARAGRAPH, slot="main", text="Plants make food using sunlight."),
        ],
    )
    html_out = render_page_html(book, page)
    assert "break-inside: avoid;" in html_out
    assert "orphans: 3;" in html_out
    assert "widows: 3;" in html_out


def test_preflight_qa_detects_overflow_empty_toc_dpi_and_page_count(tmp_path):
    book = _make_book()

    # Low-res 80x80 PNG file in project_dir
    img_path = tmp_path / "lowres.png"
    Image.new("RGB", (80, 80), color=(34, 139, 34)).save(img_path, format="PNG")

    toc_page = PageData(
        page_id="p1",
        book_id=book.book_id,
        page_number=1,
        page_type=PageType.TABLE_OF_CONTENTS,
        template_id="toc",
        title="Table of Contents",
        blocks=[
            ContentBlock(
                block_id="toc1",
                block_type=BlockType.TOC_LIST,
                slot="main",
                items=[{"title": "Overflow Lesson", "chapter": "Ch 1", "page": 9}],
            )
        ],
    )
    overflow_page = PageData(
        page_id="p2",
        book_id=book.book_id,
        page_number=2,
        page_type=PageType.EXPLANATION,
        template_id="lesson",
        title="Overflow Lesson",
        blocks=[
            ContentBlock(
                block_id="ov1",
                block_type=BlockType.PARAGRAPH,
                slot="main",
                text=" ".join(["Photosynthesis converts light energy into chemical energy."] * 95),
            ),
            ContentBlock(
                block_id="img1",
                block_type=BlockType.IMAGE_SLOT,
                slot="aside",
                slot_size="lg",
                asset_path="lowres.png",
            ),
        ],
    )
    empty_page = PageData(
        page_id="p3",
        book_id=book.book_id,
        page_number=3,
        page_type=PageType.FILL_BLANKS,
        template_id="activity",
        title="Empty Activity",
        blocks=[],
    )

    report = run_preflight_qa(book, [toc_page, overflow_page, empty_page], project_dir=tmp_path)
    assert report.passed is False
    assert report.total_pages == 3

    book_codes = {i.code for i in report.book_issues}
    assert "PAGE_COUNT_NOT_DIVISIBLE_BY_4" in book_codes
    assert "TOC_PAGE_MISMATCH" in book_codes

    p2_codes = {i.code for i in report.pages[1].issues}
    assert "TEXT_OVERFLOW" in p2_codes
    assert "LOW_IMAGE_DPI" in p2_codes

    p3_codes = {i.code for i in report.pages[2].issues}
    assert "EMPTY_OR_NEAR_EMPTY_PAGE" in p3_codes


def test_qa_and_autofix_endpoints(tmp_path, monkeypatch):
    from app.services.storage.json_storage import LocalJsonProjectStorage

    storage = LocalJsonProjectStorage(tmp_path)
    app.dependency_overrides[get_storage] = lambda: storage
    try:
        book = _make_book("qa_api_book")
        storage.create_book(book)
        p1 = PageData(
            page_id="p1",
            book_id=book.book_id,
            page_number=1,
            page_type=PageType.EXPLANATION,
            template_id="lesson",
            title="Water Cycle",
            blocks=[
                ContentBlock(
                    block_id="b1",
                    block_type=BlockType.PARAGRAPH,
                    slot="main",
                    text=" ".join(["Evaporation, condensation, and precipitation form the water cycle."] * 75),
                )
            ],
        )
        storage.save_page(p1)
        book.page_ids = [p1.page_id]
        storage.update_book(book)

        client = TestClient(app)
        res = client.get(f"/api/v1/books/{book.book_id}/qa")
        assert res.status_code == 200
        qa_data = res.json()
        assert qa_data["total_pages"] == 1
        assert any(i["code"] == "TEXT_OVERFLOW" for i in qa_data["pages"][0]["issues"])

        fix_res = client.post(f"/api/v1/books/{book.book_id}/qa/fix")
        assert fix_res.status_code == 200
        fix_data = fix_res.json()
        assert len(fix_data["fix_logs"]) >= 1
    finally:
        app.dependency_overrides.clear()
