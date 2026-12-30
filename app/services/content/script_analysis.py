"""Whole-script analysis step producing a structured ScriptAnalysisResult.

Can be backed by an AI provider in production or run deterministically offline
(used by tests and as a resilient fallback).
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from app.services.content.garbled_detector import detect_garbled_spans, detect_scripts
from app.services.content.profile_loader import detect_profile_id


class OutcomeItem(BaseModel):
    id: str
    statement: str
    bloom_level: str = "understand"


class ScriptAnalysisResult(BaseModel):
    subject: str = "General"
    languages: List[str] = Field(default_factory=lambda: ["en"])
    scripts: List[str] = Field(default_factory=lambda: ["Latin"])
    detected_grade: Optional[str] = None
    content_type: Literal["concept_lesson", "story", "practice_set", "mixed"] = "concept_lesson"
    structure_found: List[Dict[str, Any]] = Field(default_factory=list)
    outcomes: List[OutcomeItem] = Field(default_factory=list)
    key_terms: List[str] = Field(default_factory=list)
    characters: List[Dict[str, str]] = Field(default_factory=list)
    theme: str = ""
    journey_stages: List[str] = Field(default_factory=list)
    detected_profile: str = "generic"
    blend_profiles: List[str] = Field(default_factory=list)
    confidence: float = 0.5
    conflicts: List[Dict[str, str]] = Field(default_factory=list)
    garbled_spans: List[Dict[str, str]] = Field(default_factory=list)


_OUTCOME_RE = re.compile(r"\b(I can [^.?!\n]{5,120})", re.IGNORECASE)
_GRADE_RE = re.compile(r"\b(?:Grade|Class)\s+(\d{1,2})\b", re.IGNORECASE)


def analyze_script_locally(
    script_text: str,
    title: str = "",
    subject: str = "",
    configured_grade: str = "",
    profile_override: Optional[str] = None,
) -> ScriptAnalysisResult:
    """Deterministic whole-script analysis (also serves as offline/test fallback)."""
    text = script_text or ""
    profile_id, confidence, blends = detect_profile_id(text, subject=subject, override=profile_override)
    scripts = detect_scripts(text)
    garbled = detect_garbled_spans(text)

    languages: List[str] = []
    if "Latin" in scripts:
        languages.append("en")
    if "Tamil" in scripts:
        languages.append("ta")
    if "Devanagari" in scripts:
        languages.append("hi")
    if not languages:
        languages = ["en"]

    # Detect grade mentioned inside the script and flag mismatches against book config
    conflicts: List[Dict[str, str]] = []
    m_grade = _GRADE_RE.search(text)
    detected_grade = f"Grade {m_grade.group(1)}" if m_grade else None
    if detected_grade and configured_grade:
        cfg_num = "".join(ch for ch in configured_grade if ch.isdigit())
        det_num = m_grade.group(1) if m_grade else ""
        if cfg_num and det_num and cfg_num != det_num:
            conflicts.append(
                {
                    "type": "grade_mismatch",
                    "script_value": detected_grade,
                    "config_value": configured_grade,
                    "action": "flagged_for_review",
                }
            )

    # Determine content_type
    if profile_id in ("story_english", "story_tamil"):
        content_type: Literal["concept_lesson", "story", "practice_set", "mixed"] = "story"
    elif profile_id == "aptitude":
        content_type = "practice_set"
    elif blends:
        content_type = "mixed"
    else:
        content_type = "concept_lesson"

    # Extract up to 8 "I can..." outcomes
    raw_outcomes = []
    for m in _OUTCOME_RE.finditer(text):
        stmt = m.group(1).strip().rstrip(".;,")
        if stmt and stmt.lower() not in {o.lower() for o in raw_outcomes}:
            raw_outcomes.append(stmt)
        if len(raw_outcomes) >= 8:
            break
    if not raw_outcomes:
        raw_outcomes = [f"I can understand {title or 'this lesson'}"]
    outcomes = [
        OutcomeItem(id=f"O{i}", statement=stmt)
        for i, stmt in enumerate(raw_outcomes[:8], start=1)
    ]

    # Simple structure discovery
    structure: List[Dict[str, Any]] = []
    for m in re.finditer(r"^(?:Part|Chapter|Scene|Page|Unit|Exercise)\s+\d+[^\n]*", text, re.MULTILINE | re.IGNORECASE):
        structure.append({"heading": m.group(0).strip()[:120]})

    # 4-6 named journey stages
    stages = ["Explore", "Discover", "Practice", "Apply", "Reflect"]
    if content_type == "story":
        stages = ["Opening", "Rising Action", "Turning Point", "Resolution", "Moral & Talk"]
    elif content_type == "practice_set":
        stages = ["Warm Up", "Clues", "Challenge Set", "Check"]

    return ScriptAnalysisResult(
        subject=subject or profile_id,
        languages=languages,
        scripts=scripts,
        detected_grade=detected_grade,
        content_type=content_type,
        structure_found=structure,
        outcomes=outcomes,
        theme=title or "Learning Journey",
        journey_stages=stages,
        detected_profile=profile_id,
        blend_profiles=blends,
        confidence=confidence,
        conflicts=conflicts,
        garbled_spans=garbled,
    )
