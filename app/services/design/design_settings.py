from __future__ import annotations

from typing import Any, Optional
from pydantic import BaseModel

from app.services.design.config_loader import get_page_size


class DesignSettings(BaseModel):
    """Single source of truth for book visual design shared by live preview and PDF export."""

    heading_font: str = "Comic Sans MS"
    body_font: str = "Comic Sans MS"
    heading_font_size: float = 24.0
    body_font_size: Optional[float] = None
    heading_weight: str = "bold"
    body_weight: str = "bold"
    primary_color: str = "#1F3A5F"
    secondary_color: str = "#FF8A65"
    border_style: str = "modern_editorial"
    border_enabled: bool = True
    image_frame_shape: str = "rounded"  # rounded | rectangle | circle | arch
    text_alignment: str = "left"        # left | center | justify
    page_size: str = "8.5x8.5"
    orientation: str = "portrait"
    width_in: float = 8.5
    height_in: float = 8.5


def _pick(user_val: Any, script_val: Any, default_val: Any) -> Any:
    """Priority: user selection > script's own spec (when user left it unset) > default."""
    if user_val is not None and user_val != "":
        return user_val
    if script_val is not None and script_val != "":
        return script_val
    return default_val


def resolve_design_settings(book: Any, parsed: Any = None) -> DesignSettings:
    """Resolve DesignSettings with priority: user selection > script spec > default."""
    cfg = getattr(book, "config", None)
    spec = getattr(parsed, "production_spec", None) if parsed else None
    palette = getattr(spec, "palette", {}) if spec else {}

    heading_font = _pick(
        getattr(cfg, "heading_font", None),
        getattr(spec, "body_font", None),
        "Comic Sans MS",
    )
    body_font = _pick(
        getattr(cfg, "body_font", None),
        getattr(spec, "body_font", None),
        "Comic Sans MS",
    )
    heading_font_size = float(_pick(
        getattr(cfg, "heading_font_size", None),
        getattr(spec, "heading_pt", None),
        24.0,
    ))
    raw_body_sz = getattr(cfg, "body_font_size", None)
    # For structured scripts, per-page-type font sizes come from LAYOUT NOTE (p.layout.font_pt),
    # not from the Studio's free-form body_font_size default (11.0).
    body_font_size = None if parsed is not None else (float(raw_body_sz) if raw_body_sz is not None else None)

    heading_weight = _pick(getattr(cfg, "heading_font_weight", None), None, "bold")
    body_weight = _pick(getattr(cfg, "body_font_weight", None), None, "bold")

    primary_color = _pick(
        getattr(cfg, "primary_color", None),
        palette.get("navy") or palette.get("primary"),
        "#1F3A5F",
    )
    secondary_color = _pick(
        getattr(cfg, "secondary_color", None),
        palette.get("coral") or palette.get("accent"),
        "#FF8A65",
    )
    border_style = _pick(getattr(cfg, "border_style", None), None, "modern_editorial")
    border_enabled = bool(getattr(cfg, "border_enabled", True)) and border_style != "none"
    image_frame_shape = _pick(getattr(cfg, "image_shape", None), None, "rounded")
    text_alignment = _pick(getattr(cfg, "text_alignment", None), None, "left")

    if parsed is not None:
        ps_name = "8.5x8.5"
        orient = "portrait"
        w_in, h_in = 8.5, 8.5
    else:
        ps_raw = _pick(getattr(cfg, "page_size", None), None, "8.5x8.5")
        ps_name = ps_raw.value if hasattr(ps_raw, "value") else str(ps_raw)
        ps = dict(get_page_size(ps_name))

        dims = getattr(cfg, "dimensions", None)
        orient_raw = getattr(dims, "orientation", "portrait") if dims else "portrait"
        orient = orient_raw.value if hasattr(orient_raw, "value") else str(orient_raw)

        w_in = float(ps.get("width_in", 8.5))
        h_in = float(ps.get("height_in", 8.5))
        if orient.lower() == "landscape" and w_in < h_in:
            w_in, h_in = h_in, w_in
        elif orient.lower() == "portrait" and w_in > h_in:
            w_in, h_in = h_in, w_in

    return DesignSettings(
        heading_font=heading_font,
        body_font=body_font,
        heading_font_size=heading_font_size,
        body_font_size=body_font_size,
        heading_weight=heading_weight,
        body_weight=body_weight,
        primary_color=primary_color,
        secondary_color=secondary_color,
        border_style=border_style,
        border_enabled=border_enabled,
        image_frame_shape=image_frame_shape,
        text_alignment=text_alignment,
        page_size=ps_name,
        orientation=orient,
        width_in=w_in,
        height_in=h_in,
    )
