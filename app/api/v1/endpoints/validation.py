import asyncio
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core.dependencies import get_storage
from app.schemas.book import BookStatus, ValidationReport
from app.services.book.pipeline import _refresh_toc_if_present
from app.services.illustrator.client import check_bridge_health
from app.services.qa.preflight import PreflightReport, run_preflight_qa
from app.services.qa.vision_critic import critique_and_fix_pages
from app.services.rendering.page_fitter import fit_pages_with_playwright
from app.services.storage.base import ProjectStorage
from app.services.validation.validator import validate_book_project

router = APIRouter(prefix="/books/{book_id}", tags=["validation"])


@router.post("/validate", response_model=ValidationReport)
async def validate_book(book_id: str, storage: ProjectStorage = Depends(get_storage)):
    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    bridge_status = await check_bridge_health()
    report = validate_book_project(
        storage,
        book,
        bridge_available=bool(bridge_status.get("bridge_online")),
    )
    if report.passed and book.status == BookStatus.READY:
        book.status = BookStatus.VALIDATED
        storage.update_book(book)
    return report


@router.get("/validation", response_model=ValidationReport)
def get_validation_report(book_id: str, storage: ProjectStorage = Depends(get_storage)):
    report = storage.get_validation_report(book_id)
    if not report:
        raise HTTPException(status_code=404, detail="Validation report not found")
    return report


class QAFixResponse(BaseModel):
    fix_logs: List[str]
    report: PreflightReport


@router.get("/qa", response_model=PreflightReport)
async def get_book_qa(book_id: str, storage: ProjectStorage = Depends(get_storage)):
    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    pages = storage.list_pages(book_id)
    project_dir = storage.get_project_dir(book_id)
    return await asyncio.to_thread(run_preflight_qa, book, pages, project_dir)


@router.post("/qa/fix", response_model=QAFixResponse)
async def fix_book_qa(book_id: str, storage: ProjectStorage = Depends(get_storage)):
    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    pages = storage.list_pages(book_id)
    project_dir = storage.get_project_dir(book_id)

    fitted_pages, fix_logs = await asyncio.to_thread(fit_pages_with_playwright, book, pages, project_dir)
    for fp in fitted_pages:
        storage.save_page(fp)
    _refresh_toc_if_present(storage, book, fitted_pages, project_dir)
    book.page_ids = [p.page_id for p in fitted_pages]
    storage.update_book(book)

    report = await asyncio.to_thread(run_preflight_qa, book, fitted_pages, project_dir)
    return QAFixResponse(fix_logs=fix_logs, report=report)


@router.post("/quality-inspect")
async def run_quality_inspection(book_id: str, storage: ProjectStorage = Depends(get_storage)):
    from app.services.qa.workbook_inspector import inspect_workbook_pdf, save_quality_report

    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    project_dir = storage.get_project_dir(book_id)
    pdf_path = project_dir / "exports" / "book.pdf"
    expected_fonts = [
        f for f in (
            getattr(book.config, "heading_font", ""),
            getattr(book.config, "body_font", ""),
        ) if f
    ]
    report = await asyncio.to_thread(inspect_workbook_pdf, book_id, pdf_path, expected_fonts)
    save_quality_report(project_dir, report)
    return report.model_dump()


@router.get("/quality-report")
def get_quality_report(book_id: str, storage: ProjectStorage = Depends(get_storage)):
    import json

    project_dir = storage.get_project_dir(book_id)
    path = project_dir / "quality_report.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Quality report not found")
    return json.loads(path.read_text(encoding="utf-8"))


@router.post("/qa/vision-critic", response_model=QAFixResponse)
async def run_vision_critic(book_id: str, storage: ProjectStorage = Depends(get_storage)):
    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    pages = storage.list_pages(book_id)
    project_dir = storage.get_project_dir(book_id)

    fixed_pages, critic_logs = await asyncio.to_thread(critique_and_fix_pages, book, pages, project_dir)
    for fp in fixed_pages:
        storage.save_page(fp)
    report = await asyncio.to_thread(run_preflight_qa, book, fixed_pages, project_dir)
    return QAFixResponse(fix_logs=critic_logs, report=report)
