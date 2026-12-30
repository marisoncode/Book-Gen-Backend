"""Unit tests for the self-organising guide-character gallery (mocked vision provider)."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

from app.services.gallery.ingest import scan_inbox
from app.services.gallery.manifest import (
    GalleryQualityFlags,
    GalleryRecord,
    load_manifest,
    load_source_license,
)
from app.services.gallery.selector import select_guides_for_book, should_mirror


def _make_sample_image(path: Path, bg_rgb: tuple[int, int, int], fg_rgb: tuple[int, int, int]) -> None:
    arr = np.zeros((100, 100, 3), dtype=np.uint8)
    arr[:, :] = bg_rgb
    # Draw a solid subject box in the center
    arr[25:75, 30:70] = fg_rgb
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr, mode="RGB").save(path)


def test_ingest_green_and_blue_screen_and_dedupe(tmp_path: Path):
    gallery_root = tmp_path / "gallery"
    inbox = gallery_root / "inbox"
    _make_sample_image(inbox / "ravi_think.png", (0, 255, 0), (220, 80, 60))
    _make_sample_image(inbox / "meena_cheer.png", (0, 0, 255), (240, 200, 50))

    # Mock vision tagger
    calls = {"n": 0}

    def fake_tagger(_p: Path):
        calls["n"] += 1
        return {
            "character_id": f"kid_{calls['n']}",
            "gender_presentation": "girl" if calls["n"] == 2 else "boy",
            "age_range": "7-9",
            "pose": "thinking" if calls["n"] == 1 else "cheering",
            "expression": "curious",
            "facing": "left",
            "held_object": "",
            "suitable_for": ["think_and_tell"],
            "description": "Student guide character.",
            "confidence": 0.9,
            "quality_flags": {
                "cropped": False,
                "hands_ok": True,
                "has_text": False,
                "background_clean": True,
                "face_ok": True,
                "one_sided_detail": False,
            },
        }

    res1 = scan_inbox(gallery_root, vision_tagger=fake_tagger)
    assert res1["added"] == 2
    assert res1["skipped"] == 0
    assert res1["failed"] == []
    # Missing source.json licence must be reported
    assert res1["license_warning"] is not None

    records = load_manifest(gallery_root / "library")
    assert len(records) == 2
    for r in records:
        out_img = Image.open(gallery_root / r.library_path)
        assert out_img.mode == "RGBA"
        # Corners should be transparent after chroma key
        assert out_img.getpixel((0, 0))[3] == 0

    # Re-scan after copying original back into inbox must skip duplicate hash
    processed = gallery_root / "inbox" / "processed"
    orig = next(processed.glob("*.png"))
    (inbox / orig.name).write_bytes(orig.read_bytes())
    res2 = scan_inbox(gallery_root, vision_tagger=fake_tagger)
    assert res2["added"] == 0
    assert res2["skipped"] == 1


def test_selection_policies_and_rules(tmp_path: Path):
    _, warn = load_source_license(tmp_path / "no_license_dir")
    assert warn is not None

    low_conf = GalleryRecord(
        id="g_low",
        content_hash="h0",
        filename="low.png",
        library_path="library/low.png",
        character_id="k0",
        pose="thinking",
        facing="left",
        status="needs_review",
        confidence=0.3,
    )
    thinker = GalleryRecord(
        id="g_think",
        content_hash="h1",
        filename="think.png",
        library_path="library/think.png",
        character_id="k1",
        pose="curious",  # synonym of thinking
        facing="left",
        suitable_for=["think_and_tell"],
        status="approved",
        quality_score=0.95,
        quality_flags=GalleryQualityFlags(one_sided_detail=True),
    )
    cheerer = GalleryRecord(
        id="g_cheer",
        content_hash="h2",
        filename="cheer.png",
        library_path="library/cheer.png",
        character_id="k2",
        pose="excited",  # synonym of cheering
        facing="left",
        suitable_for=["celebrate"],
        status="approved",
        quality_score=0.90,
        quality_flags=GalleryQualityFlags(one_sided_detail=False),
    )

    pages = [
        {"page_number": 1, "guide_slot": {"pose_hint": "thinking", "intent": "think_and_tell", "desired_facing": "right"}},
        {"page_number": 2, "guide_slot": {"pose_hint": "thinking", "intent": "think_and_tell", "desired_facing": "right"}},
        {"page_number": 3, "guide_slot": {"pose_hint": "cheering", "intent": "celebrate", "desired_facing": "right"}},
    ]

    # Story books NEVER get guides
    story_res = select_guides_for_book(pages, [low_conf, thinker, cheerer], content_type="story")
    assert story_res["assignments"] == {}

    # Non-story selection
    res = select_guides_for_book(pages, [low_conf, thinker, cheerer], content_type="concept_lesson", max_share=1.0)
    asgn = res["assignments"]
    # Low-confidence never selected
    assert all(v["record_id"] != "g_low" for v in asgn.values())
    # Thinking page gets thinking-synonym (curious)
    assert asgn[1]["record_id"] == "g_think"
    # Mirroring skipped when one_sided_detail is True
    assert asgn[1]["mirror"] is False
    assert should_mirror(thinker, "right") is False
    assert should_mirror(cheerer, "right") is True
    # No consecutive pose repeats on page 2 (thinking blocked; gets cheerer instead)
    assert asgn[2]["record_id"] == "g_cheer"
    assert asgn[2]["mirror"] is True
    # No duplicate image used twice -> page 3 has no remaining candidate
    assert 3 not in asgn
    assert len(res["poses_missing"]) == 1
