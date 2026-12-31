from typing import List
from pathlib import Path
import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from app.core.config import settings
from app.core.dependencies import get_storage
from app.schemas.book import BookStatus, SourceAnalysis
from app.services.ai.manager import ai_service
from app.services.book.planner import analyze_book_source
from app.services.book.reference_analyzer import analyze_reference_layout
from app.services.book.source_processor import (
    extract_text_from_bytes,
    load_all_source_texts,
    save_uploaded_source,
    validate_upload_filename,
)
from app.services.storage.base import ProjectStorage

router = APIRouter(prefix="/books/{book_id}/sources", tags=["sources"])
preview_router = APIRouter(prefix="/sources", tags=["sources"])


@preview_router.post("/extract-preview")
async def extract_script_preview(file: UploadFile = File(...)):
    data = await file.read()
    try:
        safe_name = validate_upload_filename(file.filename or "script.txt")
        text, headings = extract_text_from_bytes(safe_name, data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"filename": safe_name, "text": text, "headings": headings}


class ExtractMetadataRequest(BaseModel):
    text: str


@preview_router.post("/extract-metadata")
async def extract_book_metadata(payload: ExtractMetadataRequest):
    raw = payload.text.strip()
    if not raw:
        raise HTTPException(status_code=400, detail="No content provided to extract metadata from.")

    system_prompt = (
        "Extract book metadata from the provided educational text/prompt. "
        "Return JSON with keys: title, subtitle, subject, author."
    )
    ai_json, provider = await ai_service.generate_json_with_fallback(
        raw[:4000], system_prompt=system_prompt
    )
    if ai_json and isinstance(ai_json, dict) and ai_json.get("title"):
        return {
            "title": str(ai_json.get("title", ""))[:180],
            "subtitle": str(ai_json.get("subtitle", ""))[:180],
            "subject": str(ai_json.get("subject", "General Education"))[:120],
            "author": str(ai_json.get("author", "MI WAY Studio"))[:120],
            "provider": provider,
        }

    first_line = next((ln.strip().lstrip("# ") for ln in raw.splitlines() if ln.strip()), "Educational Workbook")
    return {
        "title": first_line[:90],
        "subtitle": "",
        "subject": "General Education",
        "author": "MI WAY Studio",
        "provider": "local",
    }


@preview_router.post("/transcribe")
async def transcribe_voice_input(
    file: UploadFile = File(...),
    language: str = Form(default="en"),
):
    """
    Transcribes recorded voice audio using Groq Whisper (whisper-large-v3-turbo)
    with automatic failover between GROQ_API_KEY and GROQ_API_KEY_2.
    """
    audio_bytes = await file.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Recorded audio is empty.")

    keys = [k.strip() for k in (settings.GROQ_API_KEY, settings.GROQ_API_KEY_2) if k.strip()]
    if not keys:
        raise HTTPException(status_code=503, detail="No Groq Whisper API key configured.")

    filename = file.filename or "recording.webm"
    content_type = file.content_type or "audio/webm"
    last_err = "Transcription failed"

    async with httpx.AsyncClient(timeout=60.0) as client:
        for key in keys:
            try:
                resp = await client.post(
                    "https://api.groq.com/openai/v1/audio/transcriptions",
                    headers={"Authorization": f"Bearer {key}"},
                    files={"file": (filename, audio_bytes, content_type)},
                    data={
                        "model": "whisper-large-v3-turbo",
                        "language": language,
                        "response_format": "json",
                    },
                )
                if resp.status_code == 200:
                    data = resp.json()
                    return {
                        "text": str(data.get("text", "")).strip(),
                        "provider": "groq_whisper",
                    }
                last_err = f"HTTP {resp.status_code}: {resp.text[:200]}"
            except Exception as exc:
                last_err = str(exc)

    raise HTTPException(status_code=502, detail=f"Voice transcription error: {last_err}")


@router.post("/upload")
async def upload_source(
    book_id: str,
    file: UploadFile = File(...),
    storage: ProjectStorage = Depends(get_storage),
):
    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    data = await file.read()
    try:
        meta, extracted_text = save_uploaded_source(
            storage, book_id, file.filename or "document.txt", data
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    book.sources.append(meta)
    storage.update_book(book)
    if hasattr(storage, "sync_project_files"):
        storage.sync_project_files(book_id)
    return {
        "source": meta,
        "extracted_text_preview": extracted_text[:800],
        "total_sources": len(book.sources),
    }


@router.post("/reference")
async def upload_reference_sample(
    book_id: str,
    file: UploadFile = File(...),
    storage: ProjectStorage = Depends(get_storage),
):
    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    data = await file.read()
    filename = file.filename or "reference.png"
    project_dir = storage.get_project_dir(book_id)
    ref_dir = project_dir / "source" / "reference"
    ref_dir.mkdir(parents=True, exist_ok=True)
    (ref_dir / filename).write_bytes(data)

    blueprint = await analyze_reference_layout(book, filename, data)
    book.config.reference_blueprint = blueprint
    if blueprint.get("primary_color"):
        book.config.primary_color = str(blueprint["primary_color"])
    if blueprint.get("secondary_color"):
        book.config.secondary_color = str(blueprint["secondary_color"])
    if blueprint.get("recommended_orientation") in ("portrait", "landscape"):
        ori = blueprint["recommended_orientation"]
        book.config.dimensions.orientation = ori
        if ori == "landscape":
            book.config.dimensions.width_mm = 297.0
            book.config.dimensions.height_mm = 210.0
        else:
            book.config.dimensions.width_mm = 210.0
            book.config.dimensions.height_mm = 297.0
    for m_key in ("margin_top_mm", "margin_bottom_mm", "margin_inner_mm", "margin_outer_mm"):
        if blueprint.get(m_key) is not None:
            setattr(book.config.dimensions, m_key, float(blueprint[m_key]))
    if blueprint.get("body_font_size") is not None:
        book.config.body_font_size = float(blueprint["body_font_size"])
    storage.update_book(book)
    if hasattr(storage, "sync_project_files"):
        storage.sync_project_files(book_id)
    return {"reference": blueprint, "book": book}


@router.post("/footer-image")
async def upload_footer_image(
    book_id: str,
    file: UploadFile = File(...),
    storage: ProjectStorage = Depends(get_storage),
):
    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    ext = Path(file.filename or "footer.png").suffix.lower()
    if ext not in {".png", ".jpg", ".jpeg", ".svg"}:
        raise HTTPException(status_code=400, detail="Footer image must be PNG, JPG, or SVG.")
    data = await file.read()
    project_dir = storage.get_project_dir(book_id)
    rel_path = f"assets/images/footer_logo{ext}"
    target = project_dir / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    book.config.footer_image_path = rel_path
    if getattr(book.config, "logo", None) is not None:
        book.config.logo.custom_logo_path = rel_path
    storage.update_book(book)
    if hasattr(storage, "sync_project_files"):
        storage.sync_project_files(book_id)
    return {"footer_image_path": rel_path, "book": book}


@router.get("/script/download")
def download_original_script(
    book_id: str,
    storage: ProjectStorage = Depends(get_storage),
):
    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    parts = []
    if (book.prompt_text or "").strip():
        parts.append(book.prompt_text.strip())
    if (book.script_text or "").strip():
        parts.append(book.script_text.strip())
    if not parts:
        raise HTTPException(status_code=404, detail="No script or prompt saved for this book")
    body = "\n\n".join(parts)
    safe_title = "".join(c if c.isalnum() or c in ("_", "-") else "_" for c in (book.config.title or book_id)).strip("_") or book_id
    return Response(
        content=body.encode("utf-8"),
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_title}_original_script.txt"'},
    )


@router.get("/{source_id}/download")
def download_uploaded_source(
    book_id: str,
    source_id: str,
    storage: ProjectStorage = Depends(get_storage),
):
    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    meta = next((s for s in book.sources if s.source_id == source_id), None)
    if not meta:
        raise HTTPException(status_code=404, detail="Source file not found")
    project_dir = storage.get_project_dir(book_id)
    raw_path = project_dir / "source" / f"{meta.source_id}_{meta.filename}"
    if not raw_path.exists():
        # Fallback if extracted text exists even when raw file is missing
        txt_path = project_dir / "source" / f"{meta.source_id}.txt"
        if txt_path.exists():
            return FileResponse(
                path=str(txt_path),
                filename=f"{Path(meta.filename).stem}.txt",
                media_type="text/plain; charset=utf-8",
            )
        raise HTTPException(status_code=404, detail="Original uploaded file missing")
    return FileResponse(path=str(raw_path), filename=meta.filename)


@router.post("/analyze", response_model=SourceAnalysis)
async def analyze_sources(
    book_id: str,
    storage: ProjectStorage = Depends(get_storage),
):
    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    combined_text = load_all_source_texts(storage, book_id)
    if not combined_text.strip():
        combined_text = f"{book.config.title}. {book.config.subject}. {book.config.topic}"

    analysis = await analyze_book_source(book, combined_text)
    book.analysis = analysis
    book.status = BookStatus.ANALYZED
    storage.update_book(book)
    return analysis


@router.get("/analysis", response_model=SourceAnalysis)
def get_analysis(book_id: str, storage: ProjectStorage = Depends(get_storage)):
    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    if not book.analysis:
        raise HTTPException(status_code=404, detail="Source analysis not yet generated")
    return book.analysis
