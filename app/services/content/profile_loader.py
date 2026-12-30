"""Data-driven subject profile loader, detector, and blender.

Profiles live as JSON files in `backend/app/services/content/profiles/`.
Adding a new subject requires only adding a new JSON file — zero code changes.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

PROFILES_DIR = Path(__file__).resolve().parent / "profiles"


def load_all_profiles() -> Dict[str, Dict[str, Any]]:
    profiles: Dict[str, Dict[str, Any]] = {}
    if not PROFILES_DIR.exists():
        return profiles
    for path in sorted(PROFILES_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        pid = str(data.get("id") or path.stem)
        profiles[pid] = data
    return profiles


def get_profile(profile_id: str) -> Dict[str, Any]:
    profiles = load_all_profiles()
    if profile_id in profiles:
        return profiles[profile_id]
    return profiles.get("generic", {"id": "generic", "allowed_response_types": ["box"], "page_rhythm": []})


def detect_profile_id(text: str, subject: str = "", override: Optional[str] = None) -> tuple[str, float, List[str]]:
    """Detect primary profile ID, confidence (0..1), and optional blend profile IDs."""
    profiles = load_all_profiles()
    if override and override in profiles:
        return override, 1.0, []

    combined = f"{subject} {text}".lower()
    # Tamil Unicode block check gives a strong signal for Tamil story scripts
    has_tamil = any("\u0b80" <= ch <= "\u0bff" for ch in text)

    scores: Dict[str, int] = {}
    for pid, pdata in profiles.items():
        if pid == "generic":
            continue
        score = 0
        for kw in pdata.get("match_keywords", []):
            kw_low = str(kw).lower()
            if kw_low in combined:
                score += 2 if kw_low in (subject or "").lower() else 1
        if pid == "story_tamil" and has_tamil:
            score += 4
        if score > 0:
            scores[pid] = score

    if not scores:
        return "generic", 0.3, []

    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    primary_id, top_score = ranked[0]
    total = sum(scores.values()) or 1
    confidence = round(min(0.99, max(0.35, top_score / total + 0.15)), 2)

    blends: List[str] = []
    if len(ranked) > 1 and ranked[1][1] >= max(2, int(top_score * 0.55)):
        blends.append(ranked[1][0])

    return primary_id, confidence, blends


def blend_profiles(primary_id: str, blend_ids: Optional[List[str]] = None) -> Dict[str, Any]:
    """Merge a primary profile with optional secondary profiles."""
    primary = dict(get_profile(primary_id))
    if not blend_ids:
        return primary

    allowed: List[str] = list(primary.get("allowed_response_types", []))
    fragments: List[str] = [str(primary.get("prompt_fragment", "")).strip()]

    for bid in blend_ids:
        if bid == primary_id:
            continue
        sec = get_profile(bid)
        for rt in sec.get("allowed_response_types", []):
            if rt not in allowed:
                allowed.append(rt)
        frag = str(sec.get("prompt_fragment", "")).strip()
        if frag and frag not in fragments:
            fragments.append(frag)

    primary["allowed_response_types"] = allowed
    primary["prompt_fragment"] = " ".join(f for f in fragments if f)
    primary["blended_with"] = [b for b in blend_ids if b != primary_id]
    return primary
