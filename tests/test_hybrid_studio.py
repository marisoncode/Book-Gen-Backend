from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.dependencies import get_storage
from app.main import app
from app.schemas.book import (
    BlockType,
    BookConfig,
    BookProject,
    ContentBlock,
    InputMode,
    LogoPosition,
    LogoSettings,
    OutlinePageSpec,
    PageData,
    PageType,
    SourceAnalysis,
    TypographyElementStyle,
    TypographySettings,
)
from app.services.assets.asset_manager import _build_art_directed_prompt
from app.services.book.migration import migrate_page_to_blocks
from app.services.book.pipeline import run_full_book_generation
from app.services.book.planner import (
    _local_outline,
    is_user_content_mode,
    parse_source_to_structured_blocks,
)
from app.services.content.generator import generate_page_content
from app.services.design.border_generator import get_border_safe_padding_mm
from app.services.design.layout_engine import compose_page_layout
from app.services.design.themes import (
    GRADE_OPTIONS,
    SUBJECT_OPTIONS,
    get_grade_min_body_pt,
    get_subject_meta,
    resolve_logo_position,
)
from app.services.export.pdf_exporter import export_book_to_pdf
from app.services.rendering.html_book_renderer import render_full_book_html
from app.services.storage.json_storage import LocalJsonProjectStorage
from app.services.validation.validator import validate_book_project


def test_grade_and_subject_catalogs_cover_all_required_options() -> None:
    assert GRADE_OPTIONS == [f"Grade {i}" for i in range(1, 13)]
    for required_sub in (
        "English",
        "Mathematics",
        "Abacus",
        "Science",
        "Physics",
        "Chemistry",
        "Biology",
        "Computer Science",
        "Social Science",
        "History",
        "Geography",
        "General Knowledge",
    ):
        assert required_sub in SUBJECT_OPTIONS

    # Additional Grade / Subject combinations
    for grade, subject in (
        ("Grade 1", "English"),
        ("Grade 3", "Mathematics"),
        ("Grade 5", "Science"),
        ("Grade 7", "Abacus"),
        ("Grade 10", "Chemistry"),
        ("Grade 12", "Physics"),
    ):
        meta = get_subject_meta(subject)
        assert meta["id"] == subject
        book = BookProject(
            book_id=f"b_{grade}_{subject}",
            config=BookConfig(title=f"{grade} {subject}", grade=grade, subject=subject),
        )
        art_prompt = _build_art_directed_prompt(book, "cover", "Cover illustration")
        assert grade in art_prompt
        assert subject in art_prompt

    assert get_grade_min_body_pt("Grade 1") == 14.0
    assert get_grade_min_body_pt("Grade 7") == 10.5


def test_mode_a_grade3_mathematics_preserves_original_content_and_renders_elements(tmp_path: Path) -> None:
    math_script = (
        "Chapter 1: Multiplication Tables\n\n"
        "Multiplication is repeated addition. When we arrange 3 rows of 4 apples, the total number of apples stays exact.\n\n"
        "3 × 4 = 12\n\n"
        "| Factor A | Factor B | Product |\n"
        "| 3 | 4 | 12 |\n"
        "| 5 | 6 | 30 |\n\n"
        "Q1. What is 7 × 8?\n"
        "Answer: 56\n\n\n"
        "Chapter 2: Division Basics\n\n"
        "Division splits a group equally among friends without changing totals.\n\n"
        "24 ÷ 6 = 4\n\n"
        "Q2. Unanswered puzzle check (3 + 4 = ?\n"
    )
    blocks, flags = parse_source_to_structured_blocks(math_script, subject="Mathematics")
    block_types = [b.block_type for b in blocks]
    assert "chapter" in block_types
    assert "math" in block_types
    assert "table" in block_types
    assert "qa_pair" in block_types
    assert any("No explicit Answer" in f or "Question block" in f for f in flags)

    book = BookProject(
        book_id="book_math_g3",
        input_mode=InputMode.SCRIPT,
        script_text=math_script,
        config=BookConfig(
            title="Primary Mathematics Workbook",
            subtitle="Multiplication & Division",
            grade="Grade 3",
            subject="Mathematics",
            border_style="classic_double",
            image_provider="none",
            logo=LogoSettings(enabled=True, mode="manual", position=LogoPosition.BOTTOM_LEFT),
            typography=TypographySettings(
                math_expression=TypographyElementStyle(font_family="Trebuchet MS", font_size=13.5, font_weight="bold"),
            ),
        ),
    )
    assert is_user_content_mode(book) is True

    spec = OutlinePageSpec(
        page_number=3,
        page_type=PageType.EXPLANATION,
        title="Multiplication Tables",
        chapter="Multiplication Tables",
        source_excerpt=math_script.split("Chapter 2")[0],
    )
    analysis = SourceAnalysis(
        main_topic="Mathematics",
        subtopics=["Multiplication Tables", "Division Basics"],
        structured_blocks=blocks,
        validation_flags=flags,
    )
    content = asyncio.run(generate_page_content(book, analysis, spec, source_text=math_script))
    assert content["_provider"] == "user_content_preserved"
    assert "3 × 4 = 12" in content["math_expressions"]
    assert len(content["tables"]) == 1
    assert content["qa_pairs"][0]["answer"] == "Answer: 56"
    assert any("repeated addition" in p for p in content["paragraphs"])

    page = migrate_page_to_blocks(compose_page_layout(book, spec, content))
    html_out = render_full_book_html(book, [page])
    assert "3 × 4 = 12" in html_out
    assert "edu-table" in html_out
    assert "Q1. What is 7 × 8?" in html_out
    assert "academy-logo pos-bottom_left" in html_out
    assert "classic_double" or "data:image/svg+xml;base64," in html_out


def test_mandatory_logo_positioning_auto_and_manual_all_corners() -> None:
    # Auto mode is deterministic per book_id across all pages of that book
    b1 = BookProject(book_id="book_alpha", config=BookConfig(title="Alpha", logo=LogoSettings(mode="auto")))
    b2 = BookProject(book_id="book_beta", config=BookConfig(title="Beta", logo=LogoSettings(mode="auto")))
    assert resolve_logo_position(b1) == resolve_logo_position(b1)
    assert resolve_logo_position(b1) in ("top_left", "top_right", "bottom_left", "bottom_right")
    assert resolve_logo_position(b2) in ("top_left", "top_right", "bottom_left", "bottom_right")

    # Manual corners + safe padding clearance
    for pos in (LogoPosition.TOP_LEFT, LogoPosition.TOP_RIGHT, LogoPosition.BOTTOM_LEFT, LogoPosition.BOTTOM_RIGHT):
        book = BookProject(
            book_id=f"book_{pos.value}",
            config=BookConfig(
                title="Corner Check",
                grade="Grade 5",
                subject="Science",
                border_style="storybook_ornate",
                logo=LogoSettings(enabled=True, mode="manual", position=pos),
            ),
        )
        assert resolve_logo_position(book) == pos.value
        pad = get_border_safe_padding_mm("storybook_ornate", logo_position=pos.value, logo_enabled=True)
        if pos.value.startswith("top_"):
            assert pad["top"] >= 27.0
        else:
            assert pad["bottom"] >= 26.0

        cover = migrate_page_to_blocks(
            PageData(
                page_id="p1",
                book_id=book.book_id,
                page_number=1,
                page_type=PageType.COVER,
                title=book.config.title,
                content_data={"title": book.config.title, "subtitle": "Test Cover"},
            )
        )
        interior = migrate_page_to_blocks(
            PageData(
                page_id="p2",
                book_id=book.book_id,
                page_number=2,
                page_type=PageType.EXPLANATION,
                title="Gravity",
                chapter="Chapter 1",
                content_data={"paragraphs": ["Gravity keeps planets in orbit around the Sun."]},
            )
        )
        html_out = render_full_book_html(book, [cover, interior])
        assert f"academy-logo pos-{pos.value}" in html_out
        assert "Grade 5" in html_out and "Science" in html_out


def test_mode_b_grade5_science_prompt_uses_common_pipeline(tmp_path: Path) -> None:
    storage = LocalJsonProjectStorage(storage_root=tmp_path / "storage")
    app.dependency_overrides[get_storage] = lambda: storage
    try:
        with TestClient(app) as client:
            res = client.post(
                "/api/v1/books",
                json={
                    "config": {
                        "title": "Exploring the Solar System",
                        "subject": "Science",
                        "grade": "Grade 5",
                        "language": "English",
                        "page_count": 8,
                        "border_style": "modern_editorial",
                        "image_provider": "svg_fallback",
                        "ai_provider": "local",
                        "logo": {"enabled": True, "mode": "manual", "position": "top_left"},
                    },
                    "input_mode": "prompt",
                    "prompt_text": "Create a Grade 5 Science educational book about the solar system, planets, gravity and space exploration.",
                    "script_text": "",
                },
            )
            assert res.status_code == 201
            book_id = res.json()["book_id"]

            cat = client.get("/api/v1/design-catalog")
            assert cat.status_code == 200
            assert "Grade 5" in cat.json()["grades"]
            assert "Abacus" in cat.json()["subjects"]

            asyncio.run(run_full_book_generation(storage, book_id, "job_mode_b"))
            pages = storage.list_pages(book_id)
            assert len(pages) == 8
            report = validate_book_project(storage, storage.get_book(book_id))
            assert report.passed is True
            assert any("Grade 5" in chk and "Science" in chk for chk in report.passed_checks)
    finally:
        app.dependency_overrides.clear()
