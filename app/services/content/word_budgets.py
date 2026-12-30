from __future__ import annotations

from typing import Any, Dict
from app.schemas.book import PageType
from app.services.book.migration import default_template_for_page_type
from app.services.design.themes import get_grade_min_body_pt


_SLOT_SCALE: Dict[str, float] = {
    "sm": 0.65,
    "md": 1.0,
    "lg": 1.35,
    "full": 1.6,
}


def compute_slot_budgets(
    template_id: str,
    body_font_pt: float = 11.5,
    slot_size: str = "md",
    grade: str = "",
    age_group: str = "",
) -> Dict[str, Any]:
    """
    Computes explicit word, line, and item capacity limits for a page template
    based on grade, effective body font size, and slot size.
    """
    effective_pt = max(body_font_pt, get_grade_min_body_pt(grade, age_group))
    font_factor = 11.5 / max(10.0, effective_pt)
    slot_factor = _SLOT_SCALE.get(slot_size, 1.0)
    scale = max(0.45, min(1.8, font_factor * slot_factor))

    def _w(base: int, lo: int = 8) -> int:
        return max(lo, int(round(base * scale)))

    if template_id == "cover":
        return {
            "template_id": "cover",
            "effective_body_pt": effective_pt,
            "slots": {
                "header": {"max_title_words": 10, "max_subtitle_words": 16},
            },
        }
    if template_id == "quiz":
        return {
            "template_id": "quiz",
            "effective_body_pt": effective_pt,
            "slots": {
                "header": {"max_words": _w(22, 10), "max_lines": 2},
                "main": {
                    "max_items": 4 if effective_pt <= 13.0 else 3,
                    "max_question_words": _w(20, 10),
                    "max_option_words": _w(8, 3),
                },
            },
        }
    if template_id == "matching":
        return {
            "template_id": "matching",
            "effective_body_pt": effective_pt,
            "slots": {
                "main": {
                    "max_items": 4 if effective_pt <= 13.5 else 3,
                    "max_left_words": _w(5, 2),
                    "max_right_words": _w(14, 6),
                },
            },
        }
    if template_id == "activity":
        return {
            "template_id": "activity",
            "effective_body_pt": effective_pt,
            "slots": {
                "header": {"max_words": _w(20, 8), "max_lines": 2},
                "main": {"max_items": 6 if effective_pt <= 12.5 else 4, "max_words_per_item": _w(14, 6)},
            },
        }
    if template_id == "back_cover":
        return {
            "template_id": "back_cover",
            "effective_body_pt": effective_pt,
            "slots": {
                "main": {"max_words": _w(70, 30), "max_lines": 8, "max_items": 4},
            },
        }
    if template_id == "answer_key":
        return {
            "template_id": "answer_key",
            "effective_body_pt": effective_pt,
            "slots": {
                "main": {"max_items": 10, "max_words_per_item": _w(14, 6)},
            },
        }

    # Default: "lesson" (and "toc")
    return {
        "template_id": template_id,
        "effective_body_pt": effective_pt,
        "slots": {
            "main": {
                "max_words": _w(215, 75),
                "max_lines": max(10, int(round(20 * scale))),
                "max_paragraphs": 4 if effective_pt <= 13.0 else 3,
                "max_vocab_items": 3,
            },
            "footer": {"max_words": _w(28, 12), "max_lines": 3},
        },
    }


def compute_budgets_for_page_type(
    page_type: PageType,
    body_font_pt: float = 11.5,
    slot_size: str = "md",
    grade: str = "",
    age_group: str = "",
) -> Dict[str, Any]:
    tpl = default_template_for_page_type(page_type)
    return compute_slot_budgets(
        template_id=tpl,
        body_font_pt=body_font_pt,
        slot_size=slot_size,
        grade=grade,
        age_group=age_group,
    )


def format_budget_prompt(budgets: Dict[str, Any]) -> str:
    slots = budgets.get("slots", {})
    lines = [
        f"STRICT SLOT CAPACITY LIMITS (template={budgets.get('template_id')}, body_font={budgets.get('effective_body_pt')}pt):"
    ]
    for slot_name, lim in slots.items():
        parts = [f"{k}={v}" for k, v in lim.items()]
        lines.append(f"  - Slot '{slot_name}': {', '.join(parts)}")
    lines.append("Do NOT exceed these word/line/item counts so the page fits without overflow.")
    return "\n".join(lines)
