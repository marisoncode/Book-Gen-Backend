from typing import List
import uuid
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel

from app.core.dependencies import get_storage
from app.schemas.book import OutlinePageSpec, PageData, PageType, SourceAnalysis
from app.services.book.migration import migrate_page_to_blocks
from app.services.book.pipeline import _refresh_toc_if_present
from app.services.content.generator import generate_page_content
from app.services.design.layout_engine import compose_page_layout
from app.services.rendering.html_book_renderer import render_page_html
from app.services.rendering.svg_renderer import render_page_to_svg
from app.services.storage.base import ProjectStorage
from app.services.storage.json_storage import atomic_write_text

router = APIRouter(prefix="/books/{book_id}/pages", tags=["pages"])


class ReorderRequest(BaseModel):
    page_ids: List[str]


class RegeneratePageRequest(BaseModel):
    mode: str = "redesign"  # "text", "redesign", "full"


class LockPageRequest(BaseModel):
    locked: bool


@router.get("", response_model=List[PageData])
def list_pages(book_id: str, storage: ProjectStorage = Depends(get_storage)):
    if not storage.get_book(book_id):
        raise HTTPException(status_code=404, detail="Book not found")
    return [migrate_page_to_blocks(p) for p in storage.list_pages(book_id)]


@router.get("/{page_id}", response_model=PageData)
def get_page(book_id: str, page_id: str, storage: ProjectStorage = Depends(get_storage)):
    page = storage.get_page(book_id, page_id)
    if not page:
        raise HTTPException(status_code=404, detail="Page not found")
    return migrate_page_to_blocks(page)


@router.put("/{page_id}", response_model=PageData)
def update_page(
    book_id: str,
    page_id: str,
    page: PageData,
    storage: ProjectStorage = Depends(get_storage),
):
    if not storage.get_book(book_id):
        raise HTTPException(status_code=404, detail="Book not found")
    existing = storage.get_page(book_id, page_id)
    if existing and existing.locked and page.locked:
        raise HTTPException(status_code=409, detail="Page is locked; unlock before editing.")
    if existing and hasattr(storage, "save_page_version"):
        storage.save_page_version(book_id, existing, reason="edit")
    page.book_id = book_id
    page.page_id = page_id
    saved = storage.save_page(page)
    project_dir = storage.get_project_dir(book_id)
    svg_text = render_page_to_svg(saved, project_dir=project_dir)
    atomic_write_text(project_dir / "svg" / f"{page_id}.svg", svg_text, backup=False)
    return saved


@router.post("/{page_id}/duplicate", response_model=PageData)
def duplicate_page(
    book_id: str,
    page_id: str,
    storage: ProjectStorage = Depends(get_storage),
):
    book = storage.get_book(book_id)
    orig = storage.get_page(book_id, page_id)
    if not book or not orig:
        raise HTTPException(status_code=404, detail="Book or page not found")
    pages = storage.list_pages(book_id)
    new_num = len(pages) + 1
    new_id = f"page_{uuid.uuid4().hex[:8]}"
    copy_page = orig.model_copy(deep=True)
    copy_page.page_id = new_id
    copy_page.page_number = new_num
    copy_page.display_page_number = str(new_num)
    copy_page.title = f"{orig.title} (Copy)"
    for el in copy_page.elements:
        el.element_id = f"{new_id}_{el.element_id.split('_', 2)[-1]}"
    storage.save_page(copy_page)
    project_dir = storage.get_project_dir(book_id)
    atomic_write_text(
        project_dir / "svg" / f"{new_id}.svg",
        render_page_to_svg(copy_page, project_dir=project_dir),
        backup=False,
    )
    book.page_ids.append(new_id)
    storage.update_book(book)
    return copy_page


@router.delete("/{page_id}")
def delete_page(book_id: str, page_id: str, storage: ProjectStorage = Depends(get_storage)):
    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    if not storage.delete_page(book_id, page_id):
        raise HTTPException(status_code=404, detail="Page not found")
    # Renumber remaining pages
    remaining = storage.list_pages(book_id)
    project_dir = storage.get_project_dir(book_id)
    for idx, p in enumerate(remaining, start=1):
        p.page_number = idx
        p.display_page_number = None if (book.config.exclude_cover_numbering and p.page_type == PageType.COVER) else str(idx)
        storage.save_page(p)
        atomic_write_text(
            project_dir / "svg" / f"{p.page_id}.svg",
            render_page_to_svg(p, project_dir=project_dir),
            backup=False,
        )
    book.page_ids = [p.page_id for p in remaining]
    storage.update_book(book)
    return {"deleted": True, "page_id": page_id}


@router.post("/reorder", response_model=List[PageData])
def reorder_pages(
    book_id: str,
    payload: ReorderRequest,
    storage: ProjectStorage = Depends(get_storage),
):
    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    pages_by_id = {p.page_id: p for p in storage.list_pages(book_id)}
    reordered: List[PageData] = []
    project_dir = storage.get_project_dir(book_id)
    for idx, pid in enumerate(payload.page_ids, start=1):
        p = pages_by_id.get(pid)
        if not p:
            continue
        p.page_number = idx
        p.display_page_number = None if (book.config.exclude_cover_numbering and p.page_type == PageType.COVER) else str(idx)
        storage.save_page(p)
        atomic_write_text(
            project_dir / "svg" / f"{p.page_id}.svg",
            render_page_to_svg(p, project_dir=project_dir),
            backup=False,
        )
        reordered.append(p)
    _refresh_toc_if_present(storage, book, reordered, project_dir)
    book.page_ids = [p.page_id for p in reordered]
    storage.update_book(book)
    return reordered


@router.post("/{page_id}/regenerate", response_model=PageData)
async def regenerate_page(
    book_id: str,
    page_id: str,
    payload: RegeneratePageRequest,
    storage: ProjectStorage = Depends(get_storage),
):
    book = storage.get_book(book_id)
    page = storage.get_page(book_id, page_id)
    if not book or not page:
        raise HTTPException(status_code=404, detail="Book or page not found")
    if page.locked:
        raise HTTPException(status_code=409, detail="Page is locked; unlock before regenerating.")
    if hasattr(storage, "save_page_version"):
        storage.save_page_version(book_id, page, reason="before_regenerate")

    analysis = book.analysis or SourceAnalysis(main_topic=book.config.topic or book.config.title)
    spec = OutlinePageSpec(
        page_number=page.page_number,
        page_type=page.page_type,
        title=page.title,
        chapter=page.chapter,
        content_description=page.title,
        design_purpose="Regenerated page",
    )
    content_data = page.content_data
    if payload.mode in ("text", "full"):
        content_data = await generate_page_content(book, analysis, spec)

    new_page = compose_page_layout(book, spec, content_data)
    new_page.page_id = page.page_id
    storage.save_page(new_page)
    project_dir = storage.get_project_dir(book_id)
    atomic_write_text(
        project_dir / "svg" / f"{new_page.page_id}.svg",
        render_page_to_svg(new_page, project_dir=project_dir),
        backup=False,
    )
    return new_page


@router.post("/{page_id}/lock", response_model=PageData)
def lock_page(
    book_id: str,
    page_id: str,
    payload: LockPageRequest,
    storage: ProjectStorage = Depends(get_storage),
):
    page = storage.get_page(book_id, page_id)
    if not page:
        raise HTTPException(status_code=404, detail="Page not found")
    page.locked = payload.locked
    return storage.save_page(page)


@router.get("/{page_id}/versions")
def list_page_versions(
    book_id: str,
    page_id: str,
    storage: ProjectStorage = Depends(get_storage),
):
    if not storage.get_page(book_id, page_id):
        raise HTTPException(status_code=404, detail="Page not found")
    if not hasattr(storage, "list_page_versions"):
        return []
    return storage.list_page_versions(book_id, page_id)


@router.post("/{page_id}/restore/{version_id}", response_model=PageData)
def restore_page_version(
    book_id: str,
    page_id: str,
    version_id: str,
    storage: ProjectStorage = Depends(get_storage),
):
    current = storage.get_page(book_id, page_id)
    if not current:
        raise HTTPException(status_code=404, detail="Page not found")
    if current.locked:
        raise HTTPException(status_code=409, detail="Page is locked; unlock before restoring a version.")
    if hasattr(storage, "save_page_version"):
        storage.save_page_version(book_id, current, reason="before_restore")
    restored = storage.restore_page_version(book_id, page_id, version_id) if hasattr(storage, "restore_page_version") else None
    if not restored:
        raise HTTPException(status_code=404, detail="Version not found")
    return restored


@router.get("/{page_id}/svg")
def get_page_svg(book_id: str, page_id: str, storage: ProjectStorage = Depends(get_storage)):
    page = storage.get_page(book_id, page_id)
    if not page:
        raise HTTPException(status_code=404, detail="Page not found")
    project_dir = storage.get_project_dir(book_id)
    svg_file = project_dir / "svg" / f"{page_id}.svg"
    if svg_file.exists():
        content = svg_file.read_text(encoding="utf-8")
    else:
        content = render_page_to_svg(page, project_dir=project_dir)
        atomic_write_text(svg_file, content, backup=False)
    return Response(content=content, media_type="image/svg+xml")


@router.get("/{page_id}/html", response_class=HTMLResponse)
def get_page_html(book_id: str, page_id: str, storage: ProjectStorage = Depends(get_storage)):
    book = storage.get_book(book_id)
    page = storage.get_page(book_id, page_id)
    if not book or not page:
        raise HTTPException(status_code=404, detail="Book or page not found")
    if "BOOK PAGE " in (book.script_text or "").upper():
        from app.services.book.script_parser import parse_structured_50_page_script
        from app.services.design.design_settings import resolve_design_settings
        from app.services.rendering.storybook_renderer import render_script_book_html

        parsed = parse_structured_50_page_script(book.script_text)
        parsed.pages = [p for p in parsed.pages if p.number == page.page_number] or parsed.pages[:1]
        settings = resolve_design_settings(book, parsed)
        html_str = render_script_book_html(parsed, settings=settings, book=book)
        return HTMLResponse(content=html_str)

    all_pages = storage.list_pages(book_id)
    project_dir = storage.get_project_dir(book_id)
    html_str = render_page_html(book, page, all_pages=all_pages, project_dir=project_dir)
    return HTMLResponse(content=html_str)
