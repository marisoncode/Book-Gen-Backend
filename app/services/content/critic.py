"""Per-page 6-point critic checklist for content quality and fidelity."""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Set

VALID_RESPONSE_TYPES: Set[str] = {
    "box",
    "ruled_lines",
    "draw_area",
    "circle",
    "join",
    "colour",
    "tick",
    "say_aloud",
}


def critique_page(
    page_dict: Dict[str, Any],
    profile: Dict[str, Any],
    grade: str = "Grade 2",
    seen_boilerplate: Optional[Set[str]] = None,
) -> List[str]:
    """Return a list of failure reason codes for a single student page."""
    reasons: List[str] = []
    seen = seen_boilerplate if seen_boilerplate is not None else set()

    # 1. Valid outcome_ids declared
    if not page_dict.get("outcome_ids"):
        reasons.append("missing_outcome_ids")

    # 2. Reading-level word budget check
    grade_key = "".join(ch for ch in (grade or "") if ch.isdigit()) or "2"
    budgets = profile.get("text_budget_per_grade", {})
    budget = budgets.get(grade_key) or budgets.get("2") or {"max_words_page": 200}
    max_words = int(budget.get("max_words_page", 200))
    body_text = str(page_dict.get("text", "") or "")
    for blk in page_dict.get("blocks", []) or []:
        if isinstance(blk, dict):
            body_text += " " + str(blk.get("text", "") or "")
    if len(body_text.split()) > int(max_words * 1.25):
        reasons.append("exceeds_word_budget")

    # 3. Every question/task block has an allowed response_type
    allowed_rt = set(profile.get("allowed_response_types", list(VALID_RESPONSE_TYPES)))
    for blk in page_dict.get("blocks", []) or []:
        if not isinstance(blk, dict):
            continue
        comp = str(blk.get("component") or "").lower()
        if comp in ("independent_task", "mixed_practice", "self_check", "question"):
            rt = blk.get("response_type")
            if not rt or rt not in allowed_rt:
                reasons.append("missing_or_invalid_response_type")
                break

    # 4. Avoid "write in your notebook" unless profile allows
    if not profile.get("allow_notebook_prompts", False):
        if "write in your notebook" in body_text.lower():
            reasons.append("disallowed_notebook_prompt")

    # 5. Teacher tip present (1-2 sentences) on student pages
    if not str(page_dict.get("teacher_tip") or "").strip():
        reasons.append("missing_teacher_tip")

    # 6. Repeated boilerplate check
    for key in ("teacher_tip", "did_you_know"):
        val = str(page_dict.get(key) or "").strip().lower()
        if len(val) > 25:
            if val in seen:
                reasons.append(f"repeated_{key}")
            else:
                seen.add(val)

    return reasons
