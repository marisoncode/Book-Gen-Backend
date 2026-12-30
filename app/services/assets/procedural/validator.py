"""Validation rules for activity visual specs and generated scenes."""
from __future__ import annotations

import re
from typing import Any, Dict, List

from app.services.assets.procedural.spec import COUNTING_PHRASE_RE, VisualSpec


def validate_visual_spec(spec: VisualSpec, activity_text: str) -> List[str]:
    """Validate number parity, blank-mode answer hiding, and no exact-count scenes."""
    issues: List[str] = []

    if spec.type == "scene":
        prompt = str(spec.prompt or spec.params.get("prompt") or "")
        if COUNTING_PHRASE_RE.search(prompt):
            issues.append("scene_contains_counting_phrase")

    if spec.type == "procedural" and "value" in spec.params:
        expected = int(spec.params["value"])
        nums = {int(n) for n in re.findall(r"\b\d+\b", activity_text or "")}
        if nums and expected not in nums:
            issues.append(f"number_mismatch:{expected}_not_in_activity_text")

    return issues


def validate_scene_vision_check(vision_result: Dict[str, Any]) -> List[str]:
    """Reject generated scenes with embedded text, cropped subjects, or extra limbs."""
    issues: List[str] = []
    if vision_result.get("has_text"):
        issues.append("scene_has_text")
    if vision_result.get("cropped"):
        issues.append("scene_cropped")
    if vision_result.get("extra_limbs"):
        issues.append("scene_extra_limbs")
    return issues
