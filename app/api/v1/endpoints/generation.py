from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from app.core.dependencies import get_storage
from app.schemas.book import JobInfo
from app.services.job_queue import enqueue_book_generation
from app.services.jobs import job_manager
from app.services.storage.base import ProjectStorage

router = APIRouter(prefix="/books/{book_id}", tags=["generation"])


@router.post("/generate", response_model=JobInfo)
async def start_book_generation(
    book_id: str,
    background_tasks: BackgroundTasks,
    storage: ProjectStorage = Depends(get_storage),
):
    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")

    job = job_manager.create_job(book_id, "generate_book", "Starting book generation pipeline...")
    await enqueue_book_generation(storage, book_id, job.job_id, background_tasks=background_tasks)
    return job
