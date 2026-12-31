import re

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.core.dependencies import get_storage
from app.schemas.book import BookConfig, BookProject, PageData, PageType
from app.services.export.pdf_exporter import export_book_to_pdf
from app.services.export.svg_package import build_svg_package
from app.services.rendering.html_book_renderer import render_page_html
from app.services.storage.base import ProjectStorage

router = APIRouter(prefix="/exports", tags=["exports"])


def _safe_download_stem(book, fallback_id: str) -> str:
    title = ""
    if book is not None and getattr(book, "config", None) is not None:
        title = (book.config.title or "").strip()
    if not title:
        return fallback_id
    sanitized = re.sub(r"[^A-Za-z0-9]+", "_", title).strip("_")
    return sanitized or fallback_id


class PreviewHtmlRequest(BaseModel):
    config: BookConfig


@router.post("/preview-html")
def preview_html(payload: PreviewHtmlRequest, response: Response):
    """Renders an exact live A4 HTML replica using the same renderer as PDF export (zero DB/AI cost)."""
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    cfg = payload.config
    if not (cfg.title or "").strip() or cfg.title.strip() == "Auto-Extracted Book":
        cfg = cfg.model_copy(update={"title": "Listen and tick"})
    book = BookProject(book_id="live_preview", config=cfg)
    primary = cfg.primary_color or "#1B7F5C"
    secondary = cfg.secondary_color or "#F59E0B"
    sample_html = (
        f'<div style="background:#FFFFFF;border-radius:14px;padding:12px 16px;'
        f'box-shadow:0 3px 12px rgba(15,23,42,0.08);border-left:5.5px solid {secondary};">'
        f'<h3>1 Read with your teacher. 📖</h3>'
        f'<div class="wb-story-box"><span class="wb-story-text">I bought an orange for the rabbit. &ldquo;But nibbling carrots is my habit!&rdquo; it said.</span><span class="wb-story-icon">🐰</span></div>'
        f'</div>'
        f'<div style="background:#FFFFFF;border-radius:14px;padding:12px 16px;'
        f'box-shadow:0 3px 12px rgba(15,23,42,0.08);border-left:5.5px solid {primary};">'
        f'<h3>2 Listen &amp; Tick</h3>'
        f'<div class="wb-tile-grid">'
        f'<div class="wb-tile">🍎<div><span class="wb-chk"></span> apple</div></div>'
        f'<div class="wb-tile">⚽<div><span class="wb-chk"></span> ball</div></div>'
        f'<div class="wb-tile">🥚<div><span class="wb-chk"></span> egg</div></div>'
        f'<div class="wb-tile">🦉<div><span class="wb-chk"></span> owl</div></div>'
        f'</div></div>'
        f'<div style="background:#FFFFFF;border-radius:14px;padding:12px 16px;'
        f'box-shadow:0 3px 12px rgba(15,23,42,0.08);border-left:5.5px solid #2563EB;">'
        f'<h3>3 Write &amp; Practice</h3>'
        f'<p>Write one short sentence below:</p>'
        f'<div class="write-lines"><span></span><span></span></div>'
        f'<div class="write-lines"><span></span><span></span></div>'
        f'</div>'
    )
    sample_page = PageData(
        page_id="preview_page_001",
        book_id="live_preview",
        page_number=1,
        display_page_number="A1",
        page_type=PageType.EXPLANATION,
        template_id="lesson",
        title=cfg.title,
        chapter=f"{cfg.subject or 'English'} • {cfg.grade or 'Grade 1'}",
        dimensions=cfg.dimensions,
        content_data={
            "heading": cfg.title,
            "i_can": "listen and choose the right picture.",
            "real_life": "You see an apple at the shop. Which word goes before it?",
            "custom_html": sample_html,
            "teacher_tip": "Exact live replica of your PDF output. Adjust any font, weight, size, card style, badge, border, or header strip to see it update immediately.",
        },
    )
    html_out = render_page_html(book, sample_page, all_pages=[sample_page], project_dir=None, for_web_preview=True)
    return {"html": html_out}


@router.get("/books/{book_id}/download/svg-package")
def download_svg_package(book_id: str, storage: ProjectStorage = Depends(get_storage)):
    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    zip_path = build_svg_package(storage, book_id)
    stem = _safe_download_stem(book, book_id)
    return FileResponse(
        path=str(zip_path),
        filename=f"{stem}_svg_package.zip",
        media_type="application/zip",
    )


@router.get("/books/{book_id}/download/pdf")
def download_pdf(
    book_id: str,
    bleed_mm: float = 0.0,
    crop_marks: bool = False,
    cmyk_pdfx: bool = False,
    storage: ProjectStorage = Depends(get_storage),
):
    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    try:
        pdf_path = export_book_to_pdf(
            storage,
            book_id,
            bleed_mm=bleed_mm,
            crop_marks=crop_marks,
            cmyk_pdfx=cmyk_pdfx,
        )
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    try:
        from app.services.qa.workbook_inspector import inspect_workbook_pdf, save_quality_report

        expected_fonts = [
            f for f in (getattr(book.config, "heading_font", ""), getattr(book.config, "body_font", "")) if f
        ]
        q_report = inspect_workbook_pdf(book_id, pdf_path, expected_fonts)
        save_quality_report(storage.get_project_dir(book_id), q_report)
    except Exception:
        pass
    stem = _safe_download_stem(book, book_id)
    return FileResponse(
        path=str(pdf_path),
        filename=f"{stem}.pdf",
        media_type="application/pdf",
    )
