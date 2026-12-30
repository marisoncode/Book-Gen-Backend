import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.schemas.book import (
    BlockType,
    BookConfig,
    BookProject,
    ContentBlock,
    PageData,
    PageType,
)
from app.services.book.migration import migrate_page_to_blocks
from app.services.design.themes import get_grade_min_body_pt, resolve_design_tokens
from app.services.rendering.html_book_renderer import render_full_book_html, render_page_html


def test_design_tokens_grade_minimums_and_clamping():
    assert get_grade_min_body_pt("Grade 1", "5-7 years") == 14.0
    assert get_grade_min_body_pt("Grade 4", "8-9 years") == 12.5
    assert get_grade_min_body_pt("Grade 6", "10-12 years") == 11.5

    book = BookProject(
        book_id="test_tok",
        config=BookConfig(
            title="Early Reader",
            grade="Grade 1",
            age_group="6-7 years",
            reference_blueprint={
                "margin_top_mm": 2.0,     # should clamp to 8.0
                "margin_bottom_mm": 40.0, # should clamp to 25.0
                "margin_outer_mm": 12.0,
                "margin_inner_mm": 10.0,  # mirrored binding ensures inner >= outer + 2
                "body_font_size": 9.0,    # clamped & raised to Grade 1 min 14.0
            },
        ),
    )
    tokens = resolve_design_tokens(book)
    assert tokens["margins_mm"]["top"] == 8.0
    assert tokens["margins_mm"]["bottom"] == 25.0
    assert tokens["margins_mm"]["inner"] >= tokens["margins_mm"]["outer"] + 2.0
    assert tokens["type_scale_pt"]["body"] == 14.0


def test_migrate_legacy_page_to_blocks_and_idempotency():
    legacy = PageData(
        page_id="p_leg",
        book_id="b_leg",
        page_number=3,
        page_type=PageType.EXPLANATION,
        title="Whole Numbers",
        chapter="Chapter 1",
        content_data={
            "paragraphs": ["Whole numbers start at zero."],
            "vocabulary": [{"term": "Zero", "definition": "The starting whole number."}],
            "did_you_know": "Natural numbers start at 1.",
        },
    )
    migrated = migrate_page_to_blocks(legacy)
    assert migrated.template_id == "lesson"
    assert len(migrated.blocks) == 3
    assert [b.block_type for b in migrated.blocks] == [
        BlockType.PARAGRAPH,
        BlockType.BULLET_LIST,
        BlockType.CALLOUT,
    ]
    # Idempotent: calling again preserves existing edited blocks
    migrated.blocks[0].text = "Edited text"
    again = migrate_page_to_blocks(migrated)
    assert again.blocks[0].text == "Edited text"


def test_html_renderer_uses_blocks_and_mirrored_page_css():
    book = BookProject(
        book_id="b_html",
        config=BookConfig(title="Test Book", grade="Grade 6"),
    )
    page = PageData(
        page_id="p1",
        book_id="b_html",
        page_number=2,
        page_type=PageType.EXPLANATION,
        template_id="lesson",
        title="Lesson 1",
        chapter="Chapter 1",
        blocks=[
            ContentBlock(
                block_id="blk_1",
                block_type=BlockType.PARAGRAPH,
                slot="main",
                text="Custom edited block text appears in PDF.",
            )
        ],
    )
    html_out = render_page_html(book, page)
    assert "Custom edited block text appears in PDF." in html_out
    assert "@page :left" in html_out
    assert ".book-page:nth-child(even)" in html_out

    full_html = render_full_book_html(book, [page])
    assert "Custom edited block text appears in PDF." in full_html
