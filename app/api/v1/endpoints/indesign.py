import re

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import FileResponse

from app.core.dependencies import get_storage
from app.schemas.book import JobInfo
from app.services.indesign.client import (
    check_indesign_bridge_health,
    run_indesign_export_job,
)
from app.services.jobs import job_manager
from app.services.storage.base import ProjectStorage

router = APIRouter(prefix="/indesign", tags=["indesign"])


def _safe_download_stem(book, fallback_id: str) -> str:
    title = ""
    if book is not None and getattr(book, "config", None) is not None:
        title = (book.config.title or "").strip()
    if not title:
        return fallback_id
    sanitized = re.sub(r"[^A-Za-z0-9]+", "_", title).strip("_")
    return sanitized or fallback_id


@router.get("/status")
async def get_indesign_status():
    return await check_indesign_bridge_health()


@router.post("/books/{book_id}/export", response_model=JobInfo)
async def start_indesign_export(
    book_id: str,
    background_tasks: BackgroundTasks,
    storage: ProjectStorage = Depends(get_storage),
):
    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    job = job_manager.create_job(book_id, "export_indd", "Preparing Adobe InDesign (.indd) export...")
    background_tasks.add_task(run_indesign_export_job, storage, book_id, job.job_id)
    return job


@router.get("/books/{book_id}/download/indd")
def download_indd(book_id: str, storage: ProjectStorage = Depends(get_storage)):
    book = storage.get_book(book_id)
    project_dir = storage.get_project_dir(book_id)
    indd_file = project_dir / "exports" / "book.indd"
    if not indd_file.exists() or indd_file.stat().st_size == 0:
        raise HTTPException(status_code=404, detail="Verified .indd export not found")
    stem = _safe_download_stem(book, book_id)
    return FileResponse(
        path=str(indd_file),
        filename=f"{stem}.indd",
        media_type="application/octet-stream",
    )
