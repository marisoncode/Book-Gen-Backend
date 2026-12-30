"""Deterministic blueprint builder producing blueprint.json & content_decisions.json."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.services.content.profile_loader import blend_profiles
from app.services.content.script_analysis import ScriptAnalysisResult, analyze_script_locally


def build_blueprint(
    script_text: str,
    title: str = "",
    subject: str = "",
    grade: str = "Grade 2",
    profile_override: Optional[str] = None,
    analysis: Optional[ScriptAnalysisResult] = None,
) -> Dict[str, Any]:
    """Build a presentation-neutral blueprint with outcomes, journey, hook payoff, and real cross-refs."""
    an = analysis or analyze_script_locally(
        script_text=script_text,
        title=title,
        subject=subject,
        configured_grade=grade,
        profile_override=profile_override,
    )
    profile = blend_profiles(an.detected_profile, an.blend_profiles)
    outcome_ids = [o.id for o in an.outcomes]
    stages = an.journey_stages or ["Explore", "Practice", "Reflect"]

    pages: List[Dict[str, Any]] = []
    # Page 1: Opening / Hook page listing ALL outcomes
    pages.append(
        {
            "page_number": 1,
            "title": f"Welcome to {title or an.theme}",
            "stage": stages[0],
            "content_type": "opening",
            "outcome_ids": list(outcome_ids),
            "components": ["hook", "outcomes_list", "teacher_tip"],
            "hook_link": {"opens_hook_id": "H1"},
            "cross_refs": [],
            "teacher_tip": "Read the opening curiosity question aloud and let students share guesses before turning the page.",
        }
    )

    # Middle pages: one concept (or story beat) per outcome/stage
    for idx, o in enumerate(an.outcomes):
        pnum = idx + 2
        stage = stages[min(len(stages) - 1, (idx % max(1, len(stages) - 1)))]
        if an.content_type == "story":
            comps = ["story_beat", "think_and_tell", "teacher_tip"]
        elif an.content_type == "practice_set":
            comps = ["model", "independent_task", "teacher_tip"]
        else:
            comps = list(profile.get("page_rhythm") or ["hook", "model", "guided_activity", "independent_task", "teacher_tip"])
        pages.append(
            {
                "page_number": pnum,
                "title": o.statement.replace("I can ", "").capitalize()[:80],
                "stage": stage,
                "content_type": an.content_type,
                "outcome_ids": [o.id],
                "components": comps,
                "hook_link": {"resolves_hook_id": "H1"} if idx == len(an.outcomes) - 1 else None,
                "cross_refs": [{"target_page": 1, "label": "Look back at the opening guess"}] if idx == len(an.outcomes) - 1 else [],
                "teacher_tip": f"Check that every student can demonstrate: {o.statement}.",
            }
        )

    # Closing page: mixed practice + self_check + reflection covering ALL outcomes
    closing_num = len(pages) + 1
    pages.append(
        {
            "page_number": closing_num,
            "title": "Show What You Can Do!",
            "stage": stages[-1],
            "content_type": "closing",
            "outcome_ids": list(outcome_ids),
            "components": ["mixed_practice", "self_check", "reflection", "teacher_tip"],
            "hook_link": {"resolves_hook_id": "H1"} if not an.outcomes else None,
            "cross_refs": [{"target_page": 1, "label": "Revisit the opening outcomes"}] if outcome_ids else [],
            "teacher_tip": "Use the separate teacher answer key to review responses without marking in front of peers.",
        }
    )

    decisions: List[Dict[str, Any]] = []
    for c in an.conflicts:
        decisions.append({"category": "conflict", **c})
    for g in an.garbled_spans:
        decisions.append({"category": "garbled_text", "action": "needs_review", **g})

    return {
        "profile_id": profile["id"],
        "blended_with": profile.get("blended_with", []),
        "confidence": an.confidence,
        "content_type": an.content_type,
        "languages": an.languages,
        "scripts": an.scripts,
        "theme": an.theme,
        "journey_stages": stages,
        "outcomes": [o.model_dump() for o in an.outcomes],
        "pages": pages,
        "decisions": decisions,
    }


def save_blueprint_and_decisions(project_dir: Path, blueprint: Dict[str, Any]) -> tuple[Path, Path]:
    """Persist blueprint.json and content_decisions.json inside project_dir."""
    project_dir.mkdir(parents=True, exist_ok=True)
    bp_path = project_dir / "blueprint.json"
    cd_path = project_dir / "content_decisions.json"
    bp_path.write_text(json.dumps(blueprint, indent=2, ensure_ascii=False), encoding="utf-8")
    cd_path.write_text(json.dumps(blueprint.get("decisions", []), indent=2, ensure_ascii=False), encoding="utf-8")
    return bp_path, cd_path
