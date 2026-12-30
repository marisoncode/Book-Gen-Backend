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
from app.services.content.word_budgets import compute_slot_budgets, format_budget_prompt
from app.services.design.themes import get_grade_min_body_pt
from app.services.rendering.html_book_renderer import render_page_html
from app.services.rendering.page_fitter import MAX_FIT_ITERATIONS, fit_pages_with_playwright


def test_word_budgets_scale_by_grade_and_slot():
    g1_md = compute_slot_budgets("lesson", body_font_pt=11.0, slot_size="md", grade="Grade 1", age_group="6-7 years")
    g6_md = compute_slot_budgets("lesson", body_font_pt=11.0, slot_size="md", grade="Grade 6", age_group="11-12 years")
    g6_lg = compute_slot_budgets("lesson", body_font_pt=11.0, slot_size="lg", grade="Grade 6", age_group="11-12 years")

    # Grade 1-2 has larger min font (14pt) so tighter word budget than Grade 6
    assert g1_md["effective_body_pt"] == 14.0
    assert g1_md["slots"]["main"]["max_words"] < g6_md["slots"]["main"]["max_words"]
    assert g6_lg["slots"]["main"]["max_words"] > g6_md["slots"]["main"]["max_words"]
    prompt_str = format_budget_prompt(g1_md)
    assert "STRICT SLOT CAPACITY LIMITS" in prompt_str


def test_local_fonts_embedded_and_tamil_hindi_shaping_renders():
    book = BookProject(
        book_id="b_indic",
        config=BookConfig(title="Tamil & Hindi Test", grade="Grade 2", language="Tamil"),
    )
    page = PageData(
        page_id="p_ta",
        book_id="b_indic",
        page_number=2,
        page_type=PageType.EXPLANATION,
        template_id="lesson",
        title="எண்கள் (Numbers)",
        chapter="பாடம் 1",
        blocks=[
            ContentBlock(
                block_id="b1",
                block_type=BlockType.PARAGRAPH,
                slot="main",
                text="தமிழ்: முழு எண்கள் பூஜ்ஜியத்தில் தொடங்குகின்றன. हिन्दी: पूर्ण संख्याएँ शून्य से शुरू होती हैं।",
            )
        ],
    )
    html_out = render_page_html(book, page)
    assert 'lang="ta"' in html_out
    assert "fonts.googleapis.com" not in html_out
    assert "@font-face" in html_out
    assert "Nirmala" in html_out or "Arial" in html_out


def test_page_fitter_overflow_underfill_and_iteration_cap():
    book = BookProject(
        book_id="b_fit",
        config=BookConfig(title="Fitter Test", grade="Grade 2", age_group="7-8 years"),
    )
    min_pt = get_grade_min_body_pt("Grade 2", "7-8 years")

    # Page 1: huge overflowing paragraph (~600 words)
    long_text = " ".join(["Counting whole numbers with colorful apples and marbles is fun!"] * 75)
    overflow_page = PageData(
        page_id="p_over",
        book_id="b_fit",
        page_number=2,
        page_type=PageType.EXPLANATION,
        template_id="lesson",
        title="Overflow Page",
        chapter="Ch 1",
        blocks=[
            ContentBlock(block_id="blk_over_1", block_type=BlockType.PARAGRAPH, slot="main", text=long_text),
            ContentBlock(block_id="blk_over_2", block_type=BlockType.CALLOUT, slot="footer", text="Remember to count carefully!"),
        ],
    )

    # Page 2: very short underfilled page with sm image
    underfill_page = PageData(
        page_id="p_under",
        book_id="b_fit",
        page_number=3,
        page_type=PageType.EXPLANATION,
        template_id="lesson",
        title="Short Page",
        chapter="Ch 1",
        blocks=[
            ContentBlock(
                block_id="blk_u_img",
                block_type=BlockType.IMAGE_SLOT,
                slot="aside",
                slot_size="sm",
                svg_markup='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><circle cx="50" cy="50" r="40" fill="#1B7F5C"/></svg>',
            ),
            ContentBlock(block_id="blk_u_txt", block_type=BlockType.PARAGRAPH, slot="main", text="Short note."),
        ],
    )

    fitted, logs = fit_pages_with_playwright(book, [overflow_page, underfill_page])
    assert len(logs) >= 1
    # Ensure iteration cap (<= MAX_FIT_ITERATIONS per original page)
    p2_logs = [l for l in logs if l.startswith("P2 ")]
    assert len(p2_logs) <= MAX_FIT_ITERATIONS
    # Font size never drops below Grade 2 minimum
    over_pt = fitted[0].metadata.get("font_size_override_pt")
    if over_pt is not None:
        assert float(over_pt) >= min_pt
