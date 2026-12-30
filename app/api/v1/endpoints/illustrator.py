import re

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.core.dependencies import get_storage
from app.schemas.book import JobInfo
from app.services.export.pdf_exporter import export_book_to_pdf
from app.services.illustrator.client import (
    build_svg_package,
    check_bridge_health,
    run_illustrator_export_job,
)
from app.services.jobs import job_manager
from app.services.storage.base import ProjectStorage

router = APIRouter(prefix="/illustrator", tags=["illustrator"])


def _safe_download_stem(book, fallback_id: str) -> str:
    title = ""
    if book is not None and getattr(book, "config", None) is not None:
        title = (book.config.title or "").strip()
    if not title:
        return fallback_id
    sanitized = re.sub(r"[^A-Za-z0-9]+", "_", title).strip("_")
    return sanitized or fallback_id


class ExportRequest(BaseModel):
    outline_text: bool = False


@router.get("/status")
async def get_illustrator_status():
    return await check_bridge_health()


@router.post("/books/{book_id}/export", response_model=JobInfo)
async def start_export(
    book_id: str,
    background_tasks: BackgroundTasks,
    payload: ExportRequest = ExportRequest(),
    storage: ProjectStorage = Depends(get_storage),
):
    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    job = job_manager.create_job(book_id, "export_ai", "Preparing Adobe Illustrator export...")
    background_tasks.add_task(
        run_illustrator_export_job,
        storage,
        book_id,
        job.job_id,
        payload.outline_text,
    )
    return job


@router.get("/books/{book_id}/download/ai")
def download_ai(book_id: str, storage: ProjectStorage = Depends(get_storage)):
    book = storage.get_book(book_id)
    project_dir = storage.get_project_dir(book_id)
    ai_file = project_dir / "exports" / "book.ai"
    if not ai_file.exists() or ai_file.stat().st_size == 0:
        raise HTTPException(status_code=404, detail="Verified .ai export not found")
    stem = _safe_download_stem(book, book_id)
    return FileResponse(
        path=str(ai_file),
        filename=f"{stem}.ai",
        media_type="application/postscript",
    )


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
