import uuid
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status

from app.core.dependencies import get_storage
from app.schemas.book import (
    BookCreateRequest,
    BookProject,
    BookUpdateRequest,
    utc_now_iso,
)
from app.services.storage.base import ProjectStorage

router = APIRouter(prefix="/books", tags=["books"])


@router.post("", response_model=BookProject, status_code=status.HTTP_201_CREATED)
def create_book(
    payload: BookCreateRequest,
    storage: ProjectStorage = Depends(get_storage),
):
    book_id = f"book_{uuid.uuid4().hex[:10]}"
    now = utc_now_iso()
    book = BookProject(
        book_id=book_id,
        config=payload.config,
        input_mode=payload.input_mode,
        prompt_text=payload.prompt_text,
        script_text=payload.script_text,
        created_at=now,
        updated_at=now,
    )
    return storage.create_book(book)


@router.get("", response_model=List[BookProject])
def list_books(storage: ProjectStorage = Depends(get_storage)):
    return storage.list_books()


@router.get("/{book_id}", response_model=BookProject)
def get_book(book_id: str, storage: ProjectStorage = Depends(get_storage)):
    try:
        book = storage.get_book(book_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not book:
        raise HTTPException(status_code=404, detail="Book project not found")
    return book


@router.patch("/{book_id}", response_model=BookProject)
def update_book(
    book_id: str,
    payload: BookUpdateRequest,
    storage: ProjectStorage = Depends(get_storage),
):
    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book project not found")
    if payload.config is not None:
        book.config = payload.config
    if payload.prompt_text is not None:
        book.prompt_text = payload.prompt_text
    if payload.script_text is not None:
        book.script_text = payload.script_text
    if payload.status is not None:
        book.status = payload.status
    return storage.update_book(book)


@router.delete("/{book_id}")
def delete_book(book_id: str, storage: ProjectStorage = Depends(get_storage)):
    deleted = storage.delete_book(book_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Book project not found")
    return {"deleted": True, "book_id": book_id}


@router.post("/{book_id}/duplicate", response_model=BookProject, status_code=status.HTTP_201_CREATED)
def duplicate_book(book_id: str, storage: ProjectStorage = Depends(get_storage)):
    import shutil

    orig = storage.get_book(book_id)
    if not orig:
        raise HTTPException(status_code=404, detail="Book project not found")

    new_id = f"book_{uuid.uuid4().hex[:10]}"
    now = utc_now_iso()
    copy_book = orig.model_copy(deep=True)
    copy_book.book_id = new_id
    copy_book.config.title = f"{orig.config.title} (Copy)"
    copy_book.created_at = now
    copy_book.updated_at = now
    copy_book.last_export_path = None
    copy_book.last_export_at = None

    src_dir = storage.get_project_dir(book_id)
    dst_dir = storage.get_project_dir(new_id)
    if dst_dir.exists():
        shutil.rmtree(dst_dir)
    shutil.copytree(src_dir, dst_dir)
    saved = storage.update_book(copy_book)
    if hasattr(storage, "sync_full_book"):
        storage.sync_full_book(new_id)
    return saved


@router.get("/{book_id}/blueprint")
def get_book_blueprint(book_id: str, storage: ProjectStorage = Depends(get_storage)):
    import json

    from app.services.content.blueprint_planner import (
        build_blueprint,
        save_blueprint_and_decisions,
    )

    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book project not found")

    project_dir = storage.get_project_dir(book_id)
    bp_path = project_dir / "blueprint.json"
    if bp_path.exists():
        return json.loads(bp_path.read_text(encoding="utf-8"))

    bp = build_blueprint(
        script_text=book.script_text or book.prompt_text or "",
        title=book.config.title,
        subject=book.config.subject,
        grade=book.config.grade,
        profile_override=getattr(book.config, "profile_override", None),
    )
    save_blueprint_and_decisions(project_dir, bp)
    return bp


@router.put("/{book_id}/blueprint")
def save_book_blueprint(
    book_id: str,
    payload: dict,
    storage: ProjectStorage = Depends(get_storage),
):
    from app.services.content.blueprint_planner import save_blueprint_and_decisions

    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book project not found")

    project_dir = storage.get_project_dir(book_id)
    if payload.get("profile_id"):
        book.config.profile_override = str(payload["profile_id"])
        storage.update_book(book)
    save_blueprint_and_decisions(project_dir, payload)
    return payload
