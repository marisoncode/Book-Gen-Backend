from typing import List
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from app.schemas.book import JobInfo
from app.services.jobs import job_manager

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("/{job_id}", response_model=JobInfo)
def get_job(job_id: str):
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.get("/{job_id}/stream")
async def stream_job_progress(job_id: str):
    """SSE endpoint streaming JobInfo JSON updates until completion or failure."""
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    async def event_generator():
        async for update in job_manager.subscribe(job_id):
            yield f"data: {update.model_dump_json()}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/book/{book_id}", response_model=List[JobInfo])
def list_book_jobs(book_id: str):
    return job_manager.list_book_jobs(book_id)
