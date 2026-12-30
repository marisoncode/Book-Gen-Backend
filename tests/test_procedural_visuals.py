"""Pure SVG unit tests for the procedural activity visual engine (no Playwright required)."""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
from PIL import Image

from app.services.assets.procedural.renderers import RENDERERS, render_procedural_svg
from app.services.assets.procedural.spec import VisualSpec, normalize_visual_spec
from app.services.assets.procedural.sprites import ensure_sprite_cached, render_sprite_group_svg
from app.services.assets.procedural.validator import (
    validate_scene_vision_check,
    validate_visual_spec,
)


def test_abacus_57_has_5_tens_and_7_ones():
    svg = render_procedural_svg("spike_abacus", {"value": 57}, mode="show")
    tens_beads = len(re.findall(r'data-rod="T"', svg))
    ones_beads = len(re.findall(r'data-rod="O"', svg))
    assert tens_beads == 5
    assert ones_beads == 7


def test_blank_mode_hides_answer():
    svg = render_procedural_svg("spike_abacus", {"value": 57}, mode="blank")
    assert 'data-rod="T"' not in svg
    assert 'data-rod="O"' not in svg

    bg = render_procedural_svg("bead_groups", {"value": 43}, mode="blank")
    assert 'data-group="ten"' not in bg
    assert 'data-group="one"' not in bg


def test_all_17_renderers_produce_valid_svg():
    assert len(RENDERERS) == 17
    for name in RENDERERS:
        svg = render_procedural_svg(name, {"value": 6}, mode="show")
        assert svg.startswith("<svg ")
        assert svg.endswith("</svg>")


def test_sprite_group_places_exact_12_and_converts_counting_scene():
    scene = VisualSpec(type="scene", name="orchard", prompt="Draw 12 apples in baskets")
    normalized = normalize_visual_spec(scene)
    assert normalized.type == "sprite_group"
    assert normalized.name == "apple"
    assert normalized.params["count"] == 12

    svg = render_sprite_group_svg("apple", count=12, per_row=4)
    assert len(re.findall(r'data-sprite-idx="', svg)) == 12


def test_number_mismatch_and_scene_text_validation():
    spec = VisualSpec(type="procedural", name="spike_abacus", params={"value": 57}, mode="show")
    assert validate_visual_spec(spec, "Show the number 57 on the abacus.") == []
    issues = validate_visual_spec(spec, "Show the number 34 on the abacus.")
    assert any("number_mismatch" in i for i in issues)

    vision_issues = validate_scene_vision_check({"has_text": True, "cropped": False, "extra_limbs": False})
    assert "scene_has_text" in vision_issues


def test_missing_sprite_generated_once_and_cached(tmp_path: Path):
    sprite_dir = tmp_path / "sprites"
    calls = {"n": 0}

    def fake_gen(_name: str, raw_path: Path) -> Path:
        calls["n"] += 1
        arr = np.zeros((64, 64, 3), dtype=np.uint8)
        arr[:, :] = (255, 0, 255)  # flat magenta background
        arr[16:48, 16:48] = (220, 40, 40)  # red apple
        Image.fromarray(arr, mode="RGB").save(raw_path)
        return raw_path

    p1, created1 = ensure_sprite_cached(sprite_dir, "apple", generator_fn=fake_gen)
    assert created1 is True
    assert p1.exists()
    assert Image.open(p1).mode == "RGBA"
    assert calls["n"] == 1

    p2, created2 = ensure_sprite_cached(sprite_dir, "apple", generator_fn=fake_gen)
    assert created2 is False
    assert p2 == p1
    assert calls["n"] == 1  # reused from cache, NOT regenerated
