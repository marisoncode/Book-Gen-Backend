from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.services.book.qa_checker import QAReport, run_qa_checks
from app.services.book.script_parser import parse_script_to_book, sanitize_and_validate_book
from app.services.design.config_loader import get_age_preset, get_page_size, get_theme_preset
from app.services.design.storybook_layout import build_book_page_specs
from app.services.rendering.storybook_renderer import render_storybook_html

router = APIRouter(prefix="/storybook", tags=["storybook"])


class StorybookPreviewRequest(BaseModel):
    script_text: str
    age_group: str = "auto"
    theme: str = "Playful Kids"
    page_size: str = "8.5x8.5"
    spelling: str = "US"
    author: str = ""
    start_page: int | None = None
    end_page: int | None = None


class StorybookPreviewResponse(BaseModel):
    html: str
    qa_report: QAReport
    page_count: int
    story_count: int


@router.post("/preview", response_model=StorybookPreviewResponse)
async def preview_storybook(req: StorybookPreviewRequest) -> StorybookPreviewResponse:
    try:
        book = parse_script_to_book(
            req.script_text,
            age_group=req.age_group,
            author=req.author,
            spelling=req.spelling,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    book, parse_warnings = sanitize_and_validate_book(book, spelling=req.spelling)
    age_preset = get_age_preset(req.age_group)
    page_size = get_page_size(req.page_size)
    theme = get_theme_preset(req.theme)

    specs = build_book_page_specs(book, age_preset)
    if req.start_page is not None or req.end_page is not None:
        specs = [
            s for s in specs
            if (req.start_page is None or s.page_index >= req.start_page)
            and (req.end_page is None or s.page_index <= req.end_page)
        ]
    html = render_storybook_html(book, specs, age_preset, page_size, theme)
    qa = run_qa_checks(book, specs, expected_story_count=len(book.stories))
    qa.warnings.extend(parse_warnings)

    return StorybookPreviewResponse(
        html=html,
        qa_report=qa,
        page_count=len(specs),
        story_count=len(book.stories),
    )


@router.post("/export-pdf")
async def export_storybook_pdf(req: StorybookPreviewRequest, bleed: bool = False):
    """Exports the storybook HTML to a print-ready or screen PDF using Playwright."""
    import tempfile
    from pathlib import Path
    from fastapi.responses import FileResponse
    from app.services.book.script_parser import parse_structured_50_page_script
    from app.services.rendering.storybook_renderer import render_script_book_html

    try:
        parsed = parse_structured_50_page_script(req.script_text)
        html_str = render_script_book_html(
            parsed,
            page_size=get_page_size(req.page_size),
            theme=get_theme_preset(req.theme),
        )
    except ValueError:
        book = parse_script_to_book(
            req.script_text,
            age_group=req.age_group,
            author=req.author,
            spelling=req.spelling,
        )
        book, _ = sanitize_and_validate_book(book, spelling=req.spelling)
        age_preset = get_age_preset(req.age_group)
        page_size = get_page_size(req.page_size)
        theme = get_theme_preset(req.theme)
        specs = build_book_page_specs(book, age_preset)
        html_str = render_storybook_html(book, specs, age_preset, page_size, theme)

    try:
        from playwright.sync_api import sync_playwright  # type: ignore
    except ImportError:
        raise HTTPException(
            status_code=500,
            detail="Playwright is not installed. Run: python -m pip install playwright && python -m playwright install chromium",
        )

    out_dir = Path(tempfile.gettempdir()) / "storybook_pdfs"
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = out_dir / f"storybook_{'print' if bleed else 'screen'}.pdf"

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_content(html_str, wait_until="networkidle")
        page.evaluate("() => document.fonts.ready")
        page.pdf(path=str(pdf_path), prefer_css_page_size=True, print_background=True)
        browser.close()

    return FileResponse(
        path=str(pdf_path),
        media_type="application/pdf",
        filename=f"storybook_{'print' if bleed else 'screen'}.pdf",
    )
