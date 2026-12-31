from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from app.core.dependencies import get_storage
from app.schemas.book import BookOutline, BookStatus, SourceAnalysis, utc_now_iso
from app.services.book.planner import generate_book_outline
from app.services.storage.base import ProjectStorage

router = APIRouter(prefix="/books/{book_id}/outline", tags=["outline"])


@router.post("/generate", response_model=BookOutline)
async def create_outline(book_id: str, storage: ProjectStorage = Depends(get_storage)):
    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")

    analysis = book.analysis or SourceAnalysis(main_topic=book.config.topic or book.config.title)
    outline = await generate_book_outline(book, analysis)
    storage.save_outline(outline)
    book.status = BookStatus.OUTLINED
    storage.update_book(book)
    return outline


@router.get("", response_model=Optional[BookOutline])
def get_outline(book_id: str, storage: ProjectStorage = Depends(get_storage)):
    if not storage.get_book(book_id):
        raise HTTPException(status_code=404, detail="Book not found")
    return storage.get_outline(book_id)


@router.put("", response_model=BookOutline)
def update_outline(
    book_id: str,
    outline: BookOutline,
    storage: ProjectStorage = Depends(get_storage),
):
    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    outline.book_id = book_id
    for idx, p in enumerate(outline.pages, start=1):
        p.page_number = idx
    outline.approved = False
    outline.approved_at = None
    return storage.save_outline(outline)


@router.post("/approve", response_model=BookOutline)
def approve_outline(book_id: str, storage: ProjectStorage = Depends(get_storage)):
    book = storage.get_book(book_id)
    outline = storage.get_outline(book_id)
    if not book or not outline:
        raise HTTPException(status_code=404, detail="Book or outline not found")
    outline.approved = True
    outline.approved_at = utc_now_iso()
    saved = storage.save_outline(outline)
    book.status = BookStatus.OUTLINED
    storage.update_book(book)
    return saved
