"""Inbox scanner & ingest pipeline for the self-organising guide-character gallery."""
from __future__ import annotations

import hashlib
import logging
import shutil
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from app.services.gallery.cutout import remove_flat_background
from app.services.gallery.manifest import (
    GalleryQualityFlags,
    GalleryRecord,
    load_manifest,
    load_source_license,
    save_manifest_atomic,
)

logger = logging.getLogger(__name__)
SUPPORTED_EXTS = {".png", ".jpg", ".jpeg", ".webp"}

VisionTagger = Callable[[Path], Dict[str, Any]]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _infer_character_id(img_path: Path, inbox_dir: Path, tags: Dict[str, Any]) -> str:
    rel = img_path.relative_to(inbox_dir)
    if len(rel.parts) > 1:
        return rel.parts[0].lower().replace(" ", "_")
    stem = img_path.stem
    if "_" in stem:
        prefix = stem.split("_", 1)[0].strip().lower()
        if prefix:
            return prefix
    return str(tags.get("character_id") or "guide_1").lower().replace(" ", "_")


def _compute_quality_score(flags: GalleryQualityFlags, confidence: float) -> float:
    score = 1.0
    if flags.cropped:
        score -= 0.35
    if not flags.hands_ok:
        score -= 0.25
    if flags.has_text:
        score -= 0.20
    if not flags.background_clean:
        score -= 0.30
    if not flags.face_ok:
        score -= 0.35
    return round(max(0.0, min(1.0, score * (0.5 + 0.5 * confidence))), 2)


def _default_offline_tagger(_path: Path) -> Dict[str, Any]:
    return {
        "character_id": "guide_1",
        "gender_presentation": "unspecified",
        "age_range": "6-10",
        "pose": "neutral",
        "expression": "friendly",
        "facing": "front",
        "held_object": "",
        "suitable_for": ["intro", "worked_example"],
        "description": "Friendly student guide character.",
        "confidence": 0.55,
        "quality_flags": {
            "cropped": False,
            "hands_ok": True,
            "has_text": False,
            "background_clean": True,
            "face_ok": True,
            "one_sided_detail": False,
        },
    }


def scan_inbox(
    gallery_root: Path,
    vision_tagger: Optional[VisionTagger] = None,
    min_confidence: float = 0.65,
) -> Dict[str, Any]:
    """Scan gallery/inbox/ for new images, cutout, tag, save manifest atomically, move to processed/."""
    inbox_dir = gallery_root / "inbox"
    processed_dir = inbox_dir / "processed"
    library_dir = gallery_root / "library"
    inbox_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)
    library_dir.mkdir(parents=True, exist_ok=True)

    lic, lic_warning = load_source_license(gallery_root)
    existing = load_manifest(library_dir)
    seen_hashes = {r.content_hash for r in existing}
    tagger = vision_tagger or _default_offline_tagger

    added: List[GalleryRecord] = []
    skipped = 0
    failed: List[Dict[str, str]] = []

    candidates = [
        p for p in sorted(inbox_dir.rglob("*"))
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS and processed_dir not in p.parents
    ]

    for img_path in candidates:
        try:
            digest = _sha256_file(img_path)
            if digest in seen_hashes:
                skipped += 1
                continue

            out_name = f"{digest[:12]}.png"
            out_path = library_dir / out_name
            _, bg_clean = remove_flat_background(img_path, out_path)

            # Call vision tagger (retry once on failure)
            raw_tags: Dict[str, Any]
            try:
                raw_tags = tagger(out_path)
            except Exception:
                raw_tags = tagger(out_path)

            qf_raw = dict(raw_tags.get("quality_flags") or {})
            qf_raw["background_clean"] = bool(qf_raw.get("background_clean", True) and bg_clean)
            flags = GalleryQualityFlags.model_validate(qf_raw)
            confidence = float(raw_tags.get("confidence", 0.7))
            q_score = _compute_quality_score(flags, confidence)

            flags_ok = (not flags.cropped) and flags.hands_ok and (not flags.has_text) and flags.background_clean and flags.face_ok
            status = "approved" if (confidence >= min_confidence and flags_ok) else "needs_review"

            rec = GalleryRecord(
                id=f"gal_{digest[:10]}",
                content_hash=digest,
                filename=img_path.name,
                library_path=f"library/{out_name}",
                character_id=_infer_character_id(img_path, inbox_dir, raw_tags),
                gender_presentation=str(raw_tags.get("gender_presentation", "unspecified")),
                age_range=str(raw_tags.get("age_range", "6-10")),
                pose=str(raw_tags.get("pose", "neutral")).lower(),
                expression=str(raw_tags.get("expression", "friendly")).lower(),
                facing=raw_tags.get("facing", "front") if raw_tags.get("facing") in ("front", "left", "right") else "front",
                held_object=str(raw_tags.get("held_object", "")),
                suitable_for=list(raw_tags.get("suitable_for") or []),
                description=str(raw_tags.get("description", "")),
                quality_flags=flags,
                quality_score=q_score,
                confidence=confidence,
                status=status,
                source=lic.source,
                commercial_use=lic.commercial_use,
            )
            existing.append(rec)
            added.append(rec)
            seen_hashes.add(digest)

            dst_orig = processed_dir / img_path.name
            if dst_orig.exists():
                dst_orig = processed_dir / f"{digest[:8]}_{img_path.name}"
            shutil.move(str(img_path), str(dst_orig))
        except Exception as exc:
            logger.warning("Gallery ingest failed for %s: %s", img_path, exc)
            failed.append({"file": img_path.name, "error": str(exc)})

    save_manifest_atomic(library_dir, existing)
    return {
        "added": len(added),
        "skipped": skipped,
        "failed": failed,
        "total": len(existing),
        "license_warning": lic_warning,
    }
