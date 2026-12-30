"""FastAPI endpoints for the self-organising guide-character gallery."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException

from app.services.gallery.ingest import scan_inbox
from app.services.gallery.manifest import (
    load_manifest,
    load_source_license,
    save_manifest_atomic,
)

router = APIRouter(prefix="/gallery", tags=["gallery"])

GALLERY_ROOT = Path("storage/assets/gallery")


@router.get("/items")
def list_gallery_items(status: Optional[str] = None, pose: Optional[str] = None, character_id: Optional[str] = None):
    library_dir = GALLERY_ROOT / "library"
    records = load_manifest(library_dir)
    if status:
        records = [r for r in records if r.status == status]
    if pose:
        records = [r for r in records if r.pose == pose.lower()]
    if character_id:
        records = [r for r in records if r.character_id == character_id.lower()]
    lic, warning = load_source_license(GALLERY_ROOT)
    return {
        "items": [r.model_dump() for r in records],
        "license": lic.model_dump(),
        "license_warning": warning,
    }


@router.post("/scan")
def trigger_gallery_scan():
    return scan_inbox(GALLERY_ROOT)


@router.post("/approve-bulk")
def approve_bulk(payload: Dict[str, Any]):
    ids: List[str] = list(payload.get("ids") or [])
    library_dir = GALLERY_ROOT / "library"
    records = load_manifest(library_dir)
    updated = 0
    for r in records:
        if r.id in ids and r.status == "needs_review":
            r.status = "approved"
            updated += 1
    save_manifest_atomic(library_dir, records)
    return {"approved": updated}


@router.patch("/items/{record_id}")
def update_gallery_item(record_id: str, payload: Dict[str, Any]):
    library_dir = GALLERY_ROOT / "library"
    records = load_manifest(library_dir)
    for r in records:
        if r.id == record_id:
            for field in ("pose", "expression", "facing", "character_id", "status", "description"):
                if field in payload:
                    setattr(r, field, payload[field])
            save_manifest_atomic(library_dir, records)
            return r.model_dump()
    raise HTTPException(status_code=404, detail="Gallery item not found")
