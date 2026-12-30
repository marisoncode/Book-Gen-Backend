"""Content-engine validation rules (Phase B).

Checks:
- Outcome coverage (every outcome on >= 1 teaching page and >= 1 closing check item)
- Cross-reference target pages exist
- Reading-level budget
- Repeated boilerplate across pages
- Missing response_type on student question/task blocks
- Story fidelity (source story sentences preserved in order on story pages)
- No answer keys leaked onto student pages
"""
from __future__ import annotations

from typing import Any, Dict, List, Set

from app.services.content.critic import critique_page


def validate_content_engine_rules(
    blueprint: Dict[str, Any],
    pages: List[Dict[str, Any]],
    profile: Dict[str, Any],
    grade: str = "Grade 2",
    source_story_sentences: List[str] | None = None,
) -> List[Dict[str, str]]:
    issues: List[Dict[str, str]] = []
    valid_page_nums: Set[int] = {int(p.get("page_number", 0)) for p in pages if p.get("page_number")}
    outcomes = [str(o.get("id") if isinstance(o, dict) else o) for o in (blueprint.get("outcomes") or [])]

    covered_teach: Set[str] = set()
    covered_check: Set[str] = set()
    seen_boilerplate: Set[str] = set()

    for p in pages:
        pnum = int(p.get("page_number", 0))
        comps = {str(c).lower() for c in (p.get("components") or [])}
        oids = [str(o) for o in (p.get("outcome_ids") or [])]

        if comps & {"model", "guided_activity", "story_beat", "hook", "independent_task"}:
            covered_teach.update(oids)
        if comps & {"mixed_practice", "self_check", "reflection", "show_it"}:
            covered_check.update(oids)

        # Cross-reference integrity
        for ref in p.get("cross_refs") or []:
            target = int(ref.get("target_page", 0)) if isinstance(ref, dict) else 0
            if target and target not in valid_page_nums:
                issues.append(
                    {
                        "code": "broken_cross_ref",
                        "page": str(pnum),
                        "message": f"Cross-reference target page {target} does not exist.",
                    }
                )

        # Per-page critic checks
        for code in critique_page(p, profile, grade=grade, seen_boilerplate=seen_boilerplate):
            issues.append({"code": code, "page": str(pnum), "message": f"Page {pnum}: {code}"})

        # No answer key leaked onto student pages
        for blk in p.get("blocks", []) or []:
            if isinstance(blk, dict) and str(blk.get("component") or "").lower() == "answer_key":
                issues.append(
                    {
                        "code": "answer_key_on_student_page",
                        "page": str(pnum),
                        "message": f"Page {pnum}: answer key must be in separate teacher output.",
                    }
                )

    # Outcome coverage checks
    for oid in outcomes:
        if oid not in covered_teach:
            issues.append({"code": "uncovered_outcome", "page": "blueprint", "message": f"Outcome {oid} has no teaching page."})
        if oid not in covered_check:
            issues.append({"code": "unchecked_outcome", "page": "blueprint", "message": f"Outcome {oid} has no closing check item."})

    # Story fidelity check
    if source_story_sentences:
        combined_story = " ".join(
            str(p.get("text", "") or "")
            for p in pages
            if "story_beat" in {str(c).lower() for c in (p.get("components") or [])}
        ).lower()
        last_idx = -1
        for sent in source_story_sentences:
            s_low = sent.strip().lower()
            if not s_low:
                continue
            pos = combined_story.find(s_low, max(0, last_idx))
            if pos == -1:
                issues.append(
                    {
                        "code": "story_fidelity_missing",
                        "page": "story",
                        "message": f"Story sentence missing or reordered: {sent[:60]}",
                    }
                )
            else:
                last_idx = pos

    return issues
