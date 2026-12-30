"""Guide-character selection engine with policy enforcement and cost_report.json."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from app.services.gallery.manifest import GalleryRecord

POSE_SYNONYMS: Dict[str, Set[str]] = {
    "thinking": {"thinking", "curious", "puzzled", "wondering"},
    "cheering": {"cheering", "celebrating", "excited", "happy"},
    "pointing_left": {"pointing_left"},
    "pointing_right": {"pointing_right"},
}


def _poses_match(requested: str, candidate: str) -> bool:
    req = (requested or "").strip().lower()
    cand = (candidate or "").strip().lower()
    if not req or not cand:
        return False
    if req == cand:
        return True
    for group in POSE_SYNONYMS.values():
        if req in group and cand in group:
            return True
    return False


def should_mirror(record: GalleryRecord, desired_facing: str) -> bool:
    """Mirror only when facing is opposite AND image has NO one-sided detail."""
    if desired_facing not in ("left", "right"):
        return False
    if record.facing not in ("left", "right"):
        return False
    if record.facing == desired_facing:
        return False
    if record.quality_flags.one_sided_detail:
        return False
    return True


def select_guides_for_book(
    pages: List[Dict[str, Any]],
    records: List[GalleryRecord],
    content_type: str = "concept_lesson",
    max_per_character: int = 3,
    max_share: float = 0.6,
) -> Dict[str, Any]:
    """Select approved guide characters for pages respecting all hard & soft rules.

    Policy: content_type == 'story' NEVER uses the gallery.
    """
    if content_type == "story":
        return {"assignments": {}, "guides_used": [], "poses_missing": [], "images_generated": 0}

    approved = [r for r in records if r.status == "approved"]
    used_ids: Set[str] = set()
    char_counts: Counter[str] = Counter()
    last_pose: Optional[str] = None
    last_char: Optional[str] = None

    assignments: Dict[int, Dict[str, Any]] = {}
    guides_used: List[str] = []
    poses_missing: List[str] = []

    max_guides = max(1, int(len(pages) * max_share)) if pages else 0

    for p in pages:
        slot = p.get("guide_slot")
        if not slot or len(assignments) >= max_guides:
            continue
        pnum = int(p.get("page_number", 0))
        pose_hint = str(slot.get("pose_hint", "")).lower()
        intent = str(slot.get("intent", "")).lower()
        desired_facing = str(slot.get("desired_facing", "front")).lower()

        candidates: List[tuple[float, GalleryRecord]] = []
        for r in approved:
            # Hard rules
            if r.id in used_ids:
                continue
            if last_pose and _poses_match(last_pose, r.pose):
                continue
            if char_counts[r.character_id] >= max_per_character:
                continue

            # Soft score
            score = r.quality_score
            if pose_hint and _poses_match(pose_hint, r.pose):
                score += 2.0
            if intent and intent in [s.lower() for s in r.suitable_for]:
                score += 1.0
            if last_char and r.character_id == last_char:
                score -= 0.6  # prefer character rotation
            candidates.append((score, r))

        if not candidates:
            poses_missing.append(pose_hint or intent or f"page_{pnum}")
            continue

        candidates.sort(key=lambda pair: pair[0], reverse=True)
        chosen = candidates[0][1]
        mirror = should_mirror(chosen, desired_facing)

        used_ids.add(chosen.id)
        char_counts[chosen.character_id] += 1
        last_pose = chosen.pose
        last_char = chosen.character_id
        guides_used.append(chosen.id)

        assignments[pnum] = {
            "record_id": chosen.id,
            "library_path": chosen.library_path,
            "character_id": chosen.character_id,
            "pose": chosen.pose,
            "mirror": mirror,
        }

    return {
        "assignments": assignments,
        "guides_used": guides_used,
        "poses_missing": poses_missing,
        "images_generated": 0,
    }


def write_cost_report(project_dir: Path, report: Dict[str, Any]) -> Path:
    project_dir.mkdir(parents=True, exist_ok=True)
    path = project_dir / "cost_report.json"
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return path
