from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from app.schemas.book import (
    AssetMetadata,
    BlockType,
    BookConfig,
    BookProject,
    ContentBlock,
    OutlinePageSpec,
    PageData,
    PageType,
    SourceAnalysis,
)
from app.services.book.migration import migrate_page_to_blocks
from app.services.book.pipeline import _refresh_toc_if_present
from app.services.book.planner import select_preferred_layout
from app.services.content.generator import _attach_layout_metadata
from app.services.design.border_generator import (
    available_content_size_mm,
    build_border_inner_svg,
    get_border_safe_padding_mm,
)
from app.services.design.layout_engine import compose_page_layout
from app.services.export.pdf_exporter import export_book_to_pdf
from app.services.rendering.html_book_renderer import render_full_book_html
from app.services.rendering.page_fitter import _split_page_blocks
from app.services.storage.json_storage import LocalJsonProjectStorage


def _make_book(book_id: str = "book_grid_test", border_style: str = "storybook_ornate") -> BookProject:
    return BookProject(
        book_id=book_id,
        config=BookConfig(
            title="Primary Explorer: Stories & Math",
            subtitle="Stories, Science, and Abacus Practice",
            subject="General Education",
            age_group="6-8",
            grade="Primary",
            author="MI WAY Studio",
            publisher="MI WAY Studio",
            border_style=border_style,
            primary_color="#1B7F5C",
            secondary_color="#F59E0B",
        ),
    )


def test_border_safe_padding_and_available_content_area() -> None:
    thick_pad = get_border_safe_padding_mm("swiss_editorial")
    ornate_pad = get_border_safe_padding_mm("storybook_ornate")
    thin_pad = get_border_safe_padding_mm("simple_thin")
    none_pad = get_border_safe_padding_mm("none")

    assert thick_pad["left"] > thin_pad["left"] > none_pad["left"]
    assert ornate_pad["top"] > thin_pad["top"] > none_pad["top"]

    book_ornate = _make_book(border_style="storybook_ornate")
    book_none = _make_book(border_style="none")
    w_ornate, h_ornate = available_content_size_mm(book_ornate)
    w_none, h_none = available_content_size_mm(book_none)
    assert w_ornate < w_none
    assert h_ornate < h_none


def test_intelligent_layout_selection_all_four_modes() -> None:
    assert select_preferred_layout(PageType.STORY, word_count=75, paragraph_count=2, illustration_count=1) == "hero_top"
    assert select_preferred_layout(PageType.STORY, word_count=170, paragraph_count=3, illustration_count=1) == "split_2col"
    assert select_preferred_layout(PageType.EXPLANATION, word_count=300, paragraph_count=5, illustration_count=1) == "text_focus"
    assert select_preferred_layout(PageType.MCQ, activity_item_count=4) == "activity_grid"


def test_split_page_blocks_never_truncates_content() -> None:
    p1_text = "Paragraph one explains how honesty builds trust among friends in the village. " * 4
    p2_text = "Paragraph two tells how the clever crow dropped smooth pebbles one by one into the clay pitcher. " * 4
    page = PageData(
        page_id="page_overflow",
        book_id="b1",
        page_number=3,
        page_type=PageType.STORY,
        title="The Clever Crow",
        blocks=[
            ContentBlock(
                block_id="b_body",
                block_type=BlockType.PARAGRAPH,
                slot="main",
                text=f"{p1_text.strip()}\n\n{p2_text.strip()}",
            )
        ],
    )
    cont = _split_page_blocks(page)
    assert cont is not None
    combined = (page.blocks[0].text + " " + cont.blocks[0].text).split()
    original = (p1_text.strip() + " " + p2_text.strip()).split()
    assert combined == original
    assert cont.metadata.get("split_from") == "page_overflow"


def test_multi_type_book_renders_all_four_layouts_and_multiple_borders(tmp_path: Path) -> None:
    for border_style in ("swiss_editorial", "storybook_ornate", "simple_thin"):
        storage = LocalJsonProjectStorage(storage_root=tmp_path / border_style)
        book = _make_book(book_id=f"book_{border_style}", border_style=border_style)
        storage.create_book(book)
        project_dir = storage.get_project_dir(book.book_id)

        specs_and_content = [
            (
                OutlinePageSpec(page_number=1, page_type=PageType.COVER, title=book.config.title, chapter="Cover", requires_illustration=True),
                {"title": book.config.title, "subtitle": book.config.subtitle, "badge": "Primary"},
                True,
            ),
            (
                OutlinePageSpec(page_number=2, page_type=PageType.TABLE_OF_CONTENTS, title="Table of Contents", chapter="Front Matter"),
                {"heading": "Table of Contents"},
                False,
            ),
            (
                OutlinePageSpec(page_number=3, page_type=PageType.STORY, title="The Clever Ant", chapter="Story 1", requires_illustration=True, preferred_layout="hero_top"),
                {"heading": "The Clever Ant", "paragraphs": ["Pip the tiny ant spotted a baby beetle stranded on a leaf.", "Working together, the colony formed a chain and pulled the beetle safely ashore."]},
                True,
            ),
            (
                OutlinePageSpec(page_number=4, page_type=PageType.EXPLANATION, title="Solar System Facts", chapter="Chapter 2", requires_illustration=False, preferred_layout="text_focus"),
                {"heading": "Solar System Facts", "paragraphs": ["The Sun sits at the center of our solar system.", "Eight planets orbit around it in ellipses.", "Earth has liquid water and a protective atmosphere.", "Mars is known as the Red Planet because of iron oxide on its surface.", "Jupiter is the largest planet in our solar system."]},
                False,
            ),
            (
                OutlinePageSpec(page_number=5, page_type=PageType.STORY, title="The Honest Woodcutter", chapter="Story 2", requires_illustration=True, preferred_layout="split_2col"),
                {"heading": "The Honest Woodcutter", "paragraphs": ["Raman dropped his iron axe into the deep river while chopping firewood near the bank.", "A river spirit rose from the water holding a gleaming golden axe and asked if it was his.", "Raman shook his head truthfully and chose only his worn iron axe, earning all three."]},
                True,
            ),
            (
                OutlinePageSpec(page_number=6, page_type=PageType.MCQ, title="Abacus & Math Practice", chapter="Exercises", preferred_layout="activity_grid"),
                {
                    "heading": "Abacus & Math Practice",
                    "instructions": "Solve each addition problem using your abacus beads.",
                    "questions": [
                        {"question": "On an abacus, 3 lower beads + 1 upper bead equals:", "options": ["4", "8", "5", "6"], "correct_index": 1},
                        {"question": "What is 14 + 25?", "options": ["38", "39", "40", "41"], "correct_index": 1},
                    ],
                },
                False,
            ),
        ]

        pages: list[PageData] = []
        sample_svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 120"><rect width="200" height="120" fill="#E0F2FE"/><circle cx="100" cy="60" r="35" fill="#F59E0B"/></svg>'
        for spec, cdata, with_img in specs_and_content:
            _attach_layout_metadata(cdata, book, spec)
            asset = None
            if with_img:
                rel = f"assets/img_{spec.page_number}.svg"
                (project_dir / "assets").mkdir(parents=True, exist_ok=True)
                (project_dir / rel).write_text(sample_svg, encoding="utf-8")
                asset = AssetMetadata(asset_id=f"a_{spec.page_number}", book_id=book.book_id, filename=f"img_{spec.page_number}.svg", asset_type="illustration", source="generated_svg", relative_path=rel)
            pg = compose_page_layout(book, spec, cdata, asset=asset, svg_markup=sample_svg if with_img else None)
            pg = migrate_page_to_blocks(pg)
            storage.save_page(pg)
            pages.append(pg)

        _refresh_toc_if_present(storage, book, pages, project_dir)
        book.page_ids = [p.page_id for p in pages]
        storage.update_book(book)

        html_out = render_full_book_html(book, storage.list_pages(book.book_id), project_dir=project_dir)
        for expected_cls in ("layout-hero-top", "layout-split-2col", "layout-text-focus", "layout-activity-grid", "book-page-inner", "data:image/svg+xml;base64,", "mcq-grid-2"):
            assert expected_cls in html_out

        # Border safe area padding matches selected border_style
        safe = get_border_safe_padding_mm(border_style)
        assert f"padding: {safe['top']:g}mm {safe['right']:g}mm {safe['bottom']:g}mm {safe['left']:g}mm !important;" in html_out

        border_inner, _, _ = build_border_inner_svg(book)
        assert border_inner != ""

        assert "The Clever Ant" in html_out

        # Run live Playwright PDF export check when RUN_PLAYWRIGHT_TESTS=1
        import os
        if border_style == "storybook_ornate" and os.environ.get("RUN_PLAYWRIGHT_TESTS") == "1":
            pdf_path = export_book_to_pdf(storage, book.book_id)
            if pdf_path.exists():
                from pypdf import PdfReader
                reader = PdfReader(str(pdf_path))
                assert len(reader.pages) == len(pages)
                assert "The Clever Ant" in (reader.pages[2].extract_text() or "")
                assert "Abacus & Math Practice" in (reader.pages[5].extract_text() or "")


def test_toc_groups_story_ranges() -> None:
    from app.services.book.migration import group_toc_entries

    pages = [
        PageData(page_id="p1", book_id="b", page_number=1, page_type=PageType.COVER, title="My Book"),
        PageData(page_id="p2", book_id="b", page_number=2, page_type=PageType.TABLE_OF_CONTENTS, title="Table of Contents"),
        PageData(page_id="p3", book_id="b", page_number=3, page_type=PageType.STORY, title="The Honest Woodcutter: Lost Axe", chapter="Story 1"),
        PageData(page_id="p4", book_id="b", page_number=4, page_type=PageType.STORY, title="The Honest Woodcutter: Golden Axe", chapter="Story 1"),
        PageData(page_id="p5", book_id="b", page_number=5, page_type=PageType.STORY, title="The Honest Woodcutter: Reward", chapter="Story 1"),
        PageData(page_id="p6", book_id="b", page_number=6, page_type=PageType.STORY, title="Hot Summer Day", chapter="The Thirsty Crow"),
        PageData(page_id="p7", book_id="b", page_number=7, page_type=PageType.STORY, title="Dropping Pebbles", chapter="The Thirsty Crow"),
        PageData(page_id="p8", book_id="b", page_number=8, page_type=PageType.BACK_COVER, title="Back Cover"),
    ]
    assert group_toc_entries(pages) == [
        ("The Honest Woodcutter", "3–5"),
        ("The Thirsty Crow", "6–7"),
    ]


def test_sequential_story_splitting_and_toc_ranges() -> None:
    from app.services.book.migration import group_toc_entries
    from app.services.book.planner import _local_outline, split_script_sections

    script = (
        "The Honest Woodcutter\n\n"
        "Long ago, Raman walked into the forest with his old iron axe.\n\n"
        "Suddenly his axe slipped and sank deep into the rushing river.\n\n"
        "The river spirit tested Raman with golden and silver axes, and rewarded his honesty.\n\n\n"
        "The Thirsty Crow\n\n"
        "On a blazing summer afternoon, a little black crow searched everywhere for water.\n\n"
        "He spotted a tall clay pitcher with a little water sitting far down at the bottom.\n\n"
        "Dropping smooth pebbles one by one, he raised the water level and drank happily."
    )
    sections = split_script_sections(script)
    assert [s["title"] for s in sections] == ["The Honest Woodcutter", "The Thirsty Crow"]

    book = _make_book(book_id="b_seq")
    book.config.title = "Classic Moral Fables"
    book.config.subject = "Fables"
    book.script_text = script
    analysis = SourceAnalysis(main_topic="Classic Fables", subtopics=[s["title"] for s in sections])

    outline = _local_outline(book, analysis)
    story_specs = [sp for sp in outline.pages if sp.page_type == PageType.STORY]
    assert len(story_specs) >= 4
    chapters = [sp.chapter for sp in story_specs]
    # First half must belong strictly to The Honest Woodcutter, second half strictly to The Thirsty Crow
    first_crow = chapters.index("The Thirsty Crow")
    assert all(ch == "The Honest Woodcutter" for ch in chapters[:first_crow])
    assert all(ch == "The Thirsty Crow" for ch in chapters[first_crow:])
    assert all("Crow" not in (sp.source_excerpt or "") for sp in story_specs[:first_crow])
    assert all("Raman" not in (sp.source_excerpt or "") for sp in story_specs[first_crow:])

    built_pages = [
        PageData(
            page_id=f"p_{sp.page_number}",
            book_id=book.book_id,
            page_number=sp.page_number,
            page_type=sp.page_type,
            title=sp.title,
            chapter=sp.chapter,
            story_id=sp.story_id,
        )
        for sp in outline.pages
    ]
    assert group_toc_entries(built_pages) == [
        ("The Honest Woodcutter", f"{story_specs[0].page_number}–{story_specs[first_crow - 1].page_number}"),
        ("The Thirsty Crow", f"{story_specs[first_crow].page_number}–{story_specs[-1].page_number}"),
    ]


def test_split_2col_renders_merged_full_width_bottom_row() -> None:
    book = _make_book(book_id="b_span", border_style="classic_double")
    page = PageData(
        page_id="page_004",
        book_id=book.book_id,
        page_number=4,
        page_type=PageType.STORY,
        title="The Honest Woodcutter — Part 2",
        chapter="The Honest Woodcutter",
        story_id="story_1",
        blocks=[
            ContentBlock(
                block_id="img",
                block_type=BlockType.IMAGE_SLOT,
                slot="aside",
                svg_markup='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 150"><rect width="200" height="150" fill="#DBEAFE"/></svg>',
            ),
            ContentBlock(
                block_id="body",
                block_type=BlockType.PARAGRAPH,
                slot="main",
                text=(
                    "Paragraph 1 introduces Raman chopping wood by the river.\n\n"
                    "Paragraph 2 describes the splash when the iron axe fell.\n\n"
                    "Paragraph 3 tells how the river spirit rose with a golden axe.\n\n"
                    "Paragraph 4 shares how honesty earned Raman all three axes."
                ),
            ),
        ],
        metadata={"preferred_layout": "split_2col"},
    )
    html_out = render_full_book_html(book, [page])
    assert "layout-split-2col" in html_out
    assert "slot-col slot-full" in html_out
    assert "Paragraph 1 introduces" in html_out
    assert "Paragraph 4 shares" in html_out
