"""Pydantic schemas and atomic manifest.json / source.json persistence for the gallery."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class GalleryQualityFlags(BaseModel):
    cropped: bool = False
    hands_ok: bool = True
    has_text: bool = False
    background_clean: bool = True
    face_ok: bool = True
    one_sided_detail: bool = False


class GallerySourceLicense(BaseModel):
    source: str = ""
    commercial_use: bool = False


class GalleryRecord(BaseModel):
    id: str
    content_hash: str
    filename: str
    library_path: str
    character_id: str = "guide_1"
    gender_presentation: str = "unspecified"
    age_range: str = "6-10"
    pose: str = "neutral"
    expression: str = "friendly"
    facing: Literal["front", "left", "right"] = "front"
    held_object: str = ""
    suitable_for: List[str] = Field(default_factory=list)
    description: str = ""
    quality_flags: GalleryQualityFlags = Field(default_factory=GalleryQualityFlags)
    quality_score: float = 0.8
    confidence: float = 0.8
    status: Literal["approved", "needs_review", "rejected"] = "approved"
    source: str = ""
    commercial_use: bool = False


def load_source_license(gallery_root: Path) -> tuple[GallerySourceLicense, Optional[str]]:
    """Load storage/assets/gallery/source.json; return (license, warning_message)."""
    src_file = gallery_root / "source.json"
    if not src_file.exists():
        return GallerySourceLicense(), "Missing gallery/source.json licence file."
    data = json.loads(src_file.read_text(encoding="utf-8"))
    lic = GallerySourceLicense(
        source=str(data.get("source", "")),
        commercial_use=bool(data.get("commercial_use", False)),
    )
    if not lic.commercial_use:
        return lic, "Gallery licence does not allow commercial_use."
    return lic, None


def load_manifest(library_dir: Path) -> List[GalleryRecord]:
    manifest_path = library_dir / "manifest.json"
    if not manifest_path.exists():
        return []
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    items = raw.get("items", raw) if isinstance(raw, dict) else raw
    return [GalleryRecord.model_validate(x) for x in (items or [])]


def save_manifest_atomic(library_dir: Path, records: List[GalleryRecord]) -> Path:
    """Atomically write library/manifest.json via temp file + os.replace."""
    library_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = library_dir / "manifest.json"
    payload = {"items": [r.model_dump() for r in records]}
    fd, tmp_name = tempfile.mkstemp(dir=str(library_dir), suffix=".tmp", prefix="manifest_")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        os.replace(tmp_name, manifest_path)
    finally:
        if os.path.exists(tmp_name):
            os.remove(tmp_name)
    return manifest_path
