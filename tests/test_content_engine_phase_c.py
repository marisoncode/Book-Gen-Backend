"""Phase C tests for the presentation-neutral content engine (mocked / offline)."""
from __future__ import annotations

from pathlib import Path

from app.services.content.blueprint_planner import build_blueprint
from app.services.content.garbled_detector import detect_garbled_spans
from app.services.content.profile_loader import get_profile, load_all_profiles
from app.services.content.script_analysis import analyze_script_locally
from app.services.validation.content_engine_validator import validate_content_engine_rules

GOLDEN_DIR = Path(__file__).resolve().parent / "golden"


def _read_golden(name: str) -> str:
    return (GOLDEN_DIR / name).read_text(encoding="utf-8")


def test_all_eight_profiles_load():
    profiles = load_all_profiles()
    for pid in (
        "maths_primary",
        "abacus",
        "aptitude",
        "story_english",
        "story_tamil",
        "language_lesson",
        "evs_science",
        "generic",
    ):
        assert pid in profiles


def test_maths_unit1_blueprint_and_validation():
    text = _read_golden("maths_unit1.txt")
    bp = build_blueprint(text, title="Unit 1: Numbers up to 100", subject="Mathematics", grade="Grade 1")
    assert bp["profile_id"] == "maths_primary"
    assert len(bp["outcomes"]) >= 3
    # Opening page opens hook H1 and lists all outcomes
    assert bp["pages"][0]["hook_link"] == {"opens_hook_id": "H1"}
    all_oids = {o["id"] for o in bp["outcomes"]}
    assert set(bp["pages"][0]["outcome_ids"]) == all_oids
    # Hook is resolved later and every page has a teacher tip
    assert any((p.get("hook_link") or {}).get("resolves_hook_id") == "H1" for p in bp["pages"][1:])
    assert all(str(p.get("teacher_tip") or "").strip() for p in bp["pages"])
    # Cross-references point to real pages & all outcomes are covered and checked
    issues = validate_content_engine_rules(bp, bp["pages"], get_profile(bp["profile_id"]), grade="Grade 1")
    fatal = [i for i in issues if i["code"] in ("uncovered_outcome", "unchecked_outcome", "broken_cross_ref", "missing_teacher_tip")]
    assert fatal == []


def test_three_distinct_profiles_and_no_maths_leak():
    tamil = analyze_script_locally(_read_golden("tamil_story.txt"), title="முயலும் ஆமையும்", subject="Tamil", configured_grade="Grade 2")
    abacus = analyze_script_locally(_read_golden("abacus_grade2.txt"), title="Abacus Beads", subject="Abacus", configured_grade="Grade 2")
    apt = analyze_script_locally(_read_golden("aptitude_set10.txt"), title="Logic Puzzles", subject="Aptitude", configured_grade="Grade 3")

    assert tamil.detected_profile == "story_tamil"
    assert abacus.detected_profile == "abacus"
    assert apt.detected_profile == "aptitude"

    assert len({tamil.detected_profile, abacus.detected_profile, apt.detected_profile}) == 3

    tamil_bp = build_blueprint(_read_golden("tamil_story.txt"), title="முயலும் ஆமையும்", subject="Tamil", grade="Grade 2")
    apt_bp = build_blueprint(_read_golden("aptitude_set10.txt"), title="Logic Puzzles", subject="Aptitude", grade="Grade 3")

    tamil_dump = str(tamil_bp).lower()
    apt_dump = str(apt_bp).lower()
    assert "bead" not in tamil_dump and "tens" not in tamil_dump
    assert "bead" not in apt_dump and "tens" not in apt_dump


def test_garbled_indic_detection():
    clean = "ஒரு நாள் காட்டில் முயலும் ஆமையும்"
    assert detect_garbled_spans(clean) == []
    corrupted = "ாநாள் \ufffdகாட்டில் க்்க்"
    findings = detect_garbled_spans(corrupted)
    reasons = {f["reason"] for f in findings}
    assert "replacement_char" in reasons or "orphan_vowel_sign" in reasons
