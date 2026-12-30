from __future__ import annotations

import html
import re
import textwrap
from collections import defaultdict
from pathlib import Path
from typing import Dict, List

from app.schemas.book import ElementType, PageData, PageElement

MM_TO_PX = 3.7795275591  # 96 DPI standard CSS/SVG conversion


def mm_to_px(mm: float) -> float:
    return round(mm * MM_TO_PX, 2)


def _wrap_text(text: str, width_mm: float, font_size_pt: float) -> List[str]:
    if not text:
        return []
    text = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), text)
    # Proportional glyph width (0.48) so lines fill the full width like Google Docs before wrapping
    char_w_mm = max(1.2, font_size_pt * 0.48 * 0.3527)
    max_chars = max(10, int(width_mm / char_w_mm))
    out: List[str] = []
    for raw_line in text.split("\n"):
        if not raw_line.strip():
            out.append("")
        else:
            wrapped = textwrap.wrap(raw_line, width=max_chars, break_long_words=False)
            out.extend(wrapped or [raw_line])
    return out


def _strip_outer_svg(svg_str: str) -> tuple[str, float, float]:
    """Extracts inner SVG content and viewBox width/height for nested placement."""
    vb_match = re.search(r'viewBox="([^"]+)"', svg_str)
    vb_w, vb_h = 520.0, 320.0
    if vb_match:
        parts = vb_match.group(1).split()
        if len(parts) == 4:
            vb_w = float(parts[2])
            vb_h = float(parts[3])
    inner = re.sub(r"^.*?<svg[^>]*>", "", svg_str, flags=re.DOTALL)
    inner = re.sub(r"</svg>\s*$", "", inner, flags=re.DOTALL)
    return inner.strip(), vb_w, vb_h


def render_page_to_svg(page: PageData, project_dir: Path | None = None) -> str:
    w_px = mm_to_px(page.dimensions.width_mm)
    h_px = mm_to_px(page.dimensions.height_mm)

    layers: Dict[str, List[PageElement]] = defaultdict(list)
    for el in sorted(page.elements, key=lambda e: e.z_index):
        if el.visible:
            layers[el.layer_name].append(el)

    layer_order = [
        "Background",
        "Page Border",
        "Decorative Elements",
        "Illustrations",
        "Diagrams",
        "Headings",
        "Body Text",
        "Activities",
        "Page Numbers",
    ]
    for lname in layers:
        if lname not in layer_order:
            layer_order.append(lname)

    svg_lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{page.dimensions.width_mm}mm" height="{page.dimensions.height_mm}mm" '
        f'viewBox="0 0 {w_px} {h_px}" data-page-id="{page.page_id}" data-page-number="{page.page_number}">',
    ]

    for lname in layer_order:
        els = layers.get(lname, [])
        if not els:
            continue
        safe_lid = re.sub(r"[^a-zA-Z0-9_]", "_", lname)
        svg_lines.append(f'  <g id="layer_{safe_lid}" data-layer="{html.escape(lname)}">')
        for el in els:
            svg_lines.append(_render_element(el, project_dir))
        svg_lines.append("  </g>")

    svg_lines.append("</svg>")
    return "\n".join(svg_lines)


def _render_element(el: PageElement, project_dir: Path | None) -> str:
    x = mm_to_px(el.x_mm)
    y = mm_to_px(el.y_mm)
    w = mm_to_px(el.width_mm)
    h = mm_to_px(el.height_mm)
    st = el.style
    opacity_attr = f' opacity="{st.opacity}"' if st.opacity < 1.0 else ""
    transform = (
        f' transform="rotate({el.rotation} {x + w / 2:.2f} {y + h / 2:.2f})"'
        if el.rotation
        else ""
    )

    if el.element_type == ElementType.BORDER and el.svg_markup:
        inner, vb_w, vb_h = _strip_outer_svg(el.svg_markup)
        sx = w / vb_w
        sy = h / vb_h
        return (
            f'    <g id="{el.element_id}" transform="translate({x:.2f},{y:.2f}) scale({sx:.4f},{sy:.4f})"{opacity_attr}>\n'
            f"{inner}\n"
            f"    </g>"
        )

    if el.element_type in (
        ElementType.RECTANGLE,
        ElementType.BORDER,
        ElementType.DECORATIVE_SHAPE,
    ):
        fill = st.fill or st.background_color or "none"
        stroke = st.stroke or st.border_color or "none"
        sw = mm_to_px(st.stroke_width or st.border_width or 0)
        rx = mm_to_px(st.border_radius or 0)
        return (
            f'    <rect id="{el.element_id}" x="{x}" y="{y}" width="{w}" height="{h}" '
            f'rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{opacity_attr}{transform}/>'
        )

    if el.element_type == ElementType.CIRCLE:
        cx = round(x + w / 2, 2)
        cy = round(y + h / 2, 2)
        r = round(min(w, h) / 2, 2)
        fill = st.fill or "#1B7F5C"
        stroke = st.stroke or "none"
        return (
            f'    <circle id="{el.element_id}" cx="{cx}" cy="{cy}" r="{r}" '
            f'fill="{fill}" stroke="{stroke}"{opacity_attr}/>'
        )

    if el.element_type == ElementType.LINE:
        stroke = st.stroke or "#1E293B"
        sw = mm_to_px(st.stroke_width or 0.5)
        return (
            f'    <line id="{el.element_id}" x1="{x}" y1="{y}" x2="{x + w}" y2="{y + h}" '
            f'stroke="{stroke}" stroke-width="{sw}"{opacity_attr}/>'
        )

    if el.element_type in (ElementType.ILLUSTRATION, ElementType.SVG_DIAGRAM, ElementType.IMAGE):
        raw_svg = el.svg_markup
        if not raw_svg and el.asset_path and project_dir:
            asset_file = project_dir / el.asset_path
            if asset_file.exists():
                ext = asset_file.suffix.lower()
                if ext == ".svg":
                    raw_svg = asset_file.read_text(encoding="utf-8")
                elif ext in (".png", ".jpg", ".jpeg"):
                    import base64

                    mime = "image/png" if ext == ".png" else "image/jpeg"
                    b64 = base64.b64encode(asset_file.read_bytes()).decode("ascii")
                    data_uri = f"data:{mime};base64,{b64}"
                    rx = mm_to_px(el.style.border_radius or 3.0)
                    clip_id = f"clip_{el.element_id}"
                    return (
                        f'    <g id="{el.element_id}"{opacity_attr}{transform}>\n'
                        f'      <defs><clipPath id="{clip_id}"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}"/></clipPath></defs>\n'
                        f'      <image x="{x}" y="{y}" width="{w}" height="{h}" preserveAspectRatio="xMidYMid slice" '
                        f'clip-path="url(#{clip_id})" href="{data_uri}" xlink:href="{data_uri}"/>\n'
                        f'    </g>'
                    )
        if raw_svg:
            inner, vb_w, vb_h = _strip_outer_svg(raw_svg)
            sx = w / vb_w
            sy = h / vb_h
            scale = min(sx, sy)
            dx = x + (w - vb_w * scale) / 2
            dy = y + (h - vb_h * scale) / 2
            return (
                f'    <g id="{el.element_id}" transform="translate({dx:.2f},{dy:.2f}) scale({scale:.4f})"{opacity_attr}>\n'
                f"{inner}\n"
                f"    </g>"
            )
        return (
            f'    <rect id="{el.element_id}" x="{x}" y="{y}" width="{w}" height="{h}" '
            f'fill="#F1F5F9" stroke="#CBD5E1" stroke-width="1"/>'
        )

    # Text / Heading / Paragraph / MCQ / Activity / Page Number / Footer
    parts: List[str] = [f'    <g id="{el.element_id}"{opacity_attr}{transform}>']
    if st.background_color:
        rx = mm_to_px(st.border_radius or 0)
        b_col = st.border_color or "none"
        b_w = mm_to_px(st.border_width or 0)
        parts.append(
            f'      <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" '
            f'fill="{st.background_color}" stroke="{b_col}" stroke-width="{b_w}"/>'
        )

    font_size_pt = st.font_size or 11.0
    line_height = st.line_height or 1.4
    pad_top_px = 6 if st.background_color else 0
    avail_w_mm = max(12.0, el.width_mm - (4 if st.background_color else 0))

    # Auto-fit font size if wrapped lines would exceed element height (prevents text overlap!)
    lines = _wrap_text(el.content or "", avail_w_mm, font_size_pt)
    while font_size_pt > 7.5:
        test_px = font_size_pt * 1.3333
        test_step = test_px * line_height
        needed_px = len(lines) * test_step + pad_top_px
        if needed_px <= h + 4.0:
            break
        font_size_pt = round(font_size_pt - 0.5, 1)
        lines = _wrap_text(el.content or "", avail_w_mm, font_size_pt)

    font_size_px = round(font_size_pt * 1.3333, 2)
    line_step_px = round(font_size_px * line_height, 2)
    font_family = st.font_family or "Poppins"
    font_weight = st.font_weight or "normal"
    color = st.color or "#1E293B"
    align = st.text_align or "left"

    if align == "center":
        anchor = "middle"
        text_x = round(x + w / 2, 2)
    elif align == "right":
        anchor = "end"
        text_x = round(x + w - 4, 2)
    else:
        anchor = "start"
        text_x = round(x + (8 if st.background_color else 0), 2)

    start_y = round(y + font_size_px * 0.92 + pad_top_px, 2)
    clip_id = f"txtclip_{el.element_id}"
    parts.append(
        f'      <defs><clipPath id="{clip_id}"><rect x="{x - 2}" y="{y - 2}" width="{w + 4}" height="{h + 4}"/></clipPath></defs>'
    )
    parts.append(
        f'      <text x="{text_x}" y="{start_y}" clip-path="url(#{clip_id})" font-family="{html.escape(font_family)}, Arial, sans-serif" '
        f'font-size="{font_size_px}" font-weight="{font_weight}" text-anchor="{anchor}" fill="{color}">'
    )
    for idx, line in enumerate(lines):
        dy = 0 if idx == 0 else line_step_px
        parts.append(
            f'        <tspan x="{text_x}" dy="{dy}">{html.escape(line) if line else " "}</tspan>'
        )
    parts.append("      </text>")
    parts.append("    </g>")
    return "\n".join(parts)
