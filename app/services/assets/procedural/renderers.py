"""Deterministic inline-SVG procedural renderers (zero Playwright / cairosvg / pymupdf).

All colours come from theme tokens passed in (defaults provided for convenience).
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List

DEFAULT_THEME = {
    "primary": "#1E3A8A",
    "secondary": "#0F766E",
    "accent": "#EA580C",
    "surface": "#F8FAFC",
    "ink": "#0F172A",
    "muted": "#94A3B8",
}


def _t(theme: Dict[str, str] | None) -> Dict[str, str]:
    merged = dict(DEFAULT_THEME)
    if theme:
        merged.update(theme)
    return merged


def render_spike_abacus(params: Dict[str, Any], mode: str = "show", theme: Dict[str, str] | None = None) -> str:
    t = _t(theme)
    value = int(params.get("value", 0))
    show_hundreds = bool(params.get("hundreds", False)) or value >= 100
    h = (value // 100) % 10
    tens = (value // 10) % 10
    ones = value % 10

    rods = [("H", h), ("T", tens), ("O", ones)] if show_hundreds else [("T", tens), ("O", ones)]
    width = 180 if show_hundreds else 130
    height = 140
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" data-renderer="spike_abacus" data-mode="{mode}">']
    parts.append(f'<rect x="10" y="112" width="{width - 20}" height="18" rx="5" fill="{t["accent"]}" />')

    spacing = (width - 40) / max(1, len(rods))
    for i, (label, cnt) in enumerate(rods):
        cx = 20 + spacing * i + spacing / 2
        parts.append(f'<line x1="{cx:.1f}" y1="18" x2="{cx:.1f}" y2="112" stroke="{t["ink"]}" stroke-width="4" stroke-linecap="round" />')
        draw_cnt = 0 if mode == "blank" else (cnt if mode == "show" else max(0, cnt - 1))
        for b in range(draw_cnt):
            cy = 104 - b * 9
            parts.append(f'<circle cx="{cx:.1f}" cy="{cy}" r="4.2" fill="{t["primary"]}" stroke="#FFFFFF" stroke-width="1" data-rod="{label}" />')
        parts.append(f'<text x="{cx:.1f}" y="125" text-anchor="middle" font-size="11" font-weight="700" fill="#FFFFFF">{label}</text>')
    parts.append("</svg>")
    return "".join(parts)


def render_bead_groups(params: Dict[str, Any], mode: str = "show", theme: Dict[str, str] | None = None) -> str:
    t = _t(theme)
    value = int(params.get("value", 0))
    tens = 0 if mode == "blank" else value // 10
    ones = 0 if mode == "blank" else value % 10
    width = max(160, (tens + 1) * 34 + ones * 14)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 60" width="{width}" height="60" data-renderer="bead_groups" data-mode="{mode}">']
    for i in range(tens):
        cx = 22 + i * 32
        parts.append(f'<circle cx="{cx}" cy="30" r="12" fill="none" stroke="{t["primary"]}" stroke-width="4" data-group="ten" />')
    start_x = 22 + tens * 32 + 12
    for j in range(ones):
        cx = start_x + j * 13
        parts.append(f'<circle cx="{cx}" cy="30" r="4.5" fill="{t["secondary"]}" data-group="one" />')
    parts.append("</svg>")
    return "".join(parts)


def render_ten_frame(params: Dict[str, Any], mode: str = "show", theme: Dict[str, str] | None = None) -> str:
    t = _t(theme)
    count = max(0, min(10, int(params.get("value", 0))))
    filled = 0 if mode == "blank" else count
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 160 70" width="160" height="70" data-renderer="ten_frame">']
    for i in range(10):
        col, row = i % 5, i // 5
        x, y = 10 + col * 28, 10 + row * 28
        parts.append(f'<rect x="{x}" y="{y}" width="26" height="26" fill="#FFFFFF" stroke="{t["ink"]}" stroke-width="1.5" />')
        if i < filled:
            parts.append(f'<circle cx="{x + 13}" cy="{y + 13}" r="8" fill="{t["accent"]}" />')
    parts.append("</svg>")
    return "".join(parts)


def render_number_line(params: Dict[str, Any], mode: str = "show", theme: Dict[str, str] | None = None) -> str:
    t = _t(theme)
    start = int(params.get("start", 0))
    end = int(params.get("end", 10))
    missing = set(params.get("missing", []) if mode != "blank" else range(start + 1, end))
    n = max(2, end - start + 1)
    width = max(240, n * 28)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 64" width="{width}" height="64" data-renderer="number_line">']
    parts.append(f'<line x1="16" y1="34" x2="{width - 16}" y2="34" stroke="{t["ink"]}" stroke-width="2" />')
    step = (width - 32) / max(1, n - 1)
    for i in range(n):
        val = start + i
        x = 16 + i * step
        parts.append(f'<line x1="{x:.1f}" y1="28" x2="{x:.1f}" y2="40" stroke="{t["ink"]}" stroke-width="2" />')
        lbl = "" if val in missing else str(val)
        parts.append(f'<text x="{x:.1f}" y="55" text-anchor="middle" font-size="10" fill="{t["ink"]}">{lbl}</text>')
    parts.append("</svg>")
    return "".join(parts)


def render_hundred_chart(params: Dict[str, Any], mode: str = "show", theme: Dict[str, str] | None = None) -> str:
    t = _t(theme)
    blanks = set(params.get("blanks", []))
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 220 220" width="220" height="220" data-renderer="hundred_chart">']
    for i in range(1, 101):
        r, c = (i - 1) // 10, (i - 1) % 10
        x, y = 10 + c * 20, 10 + r * 20
        parts.append(f'<rect x="{x}" y="{y}" width="20" height="20" fill="#FFFFFF" stroke="{t["muted"]}" stroke-width="0.8" />')
        if mode != "blank" and i not in blanks:
            parts.append(f'<text x="{x + 10}" y="{y + 13}" text-anchor="middle" font-size="8" fill="{t["ink"]}">{i}</text>')
    parts.append("</svg>")
    return "".join(parts)


def render_base_ten_blocks(params: Dict[str, Any], mode: str = "show", theme: Dict[str, str] | None = None) -> str:
    t = _t(theme)
    value = int(params.get("value", 0))
    tens = 0 if mode == "blank" else value // 10
    ones = 0 if mode == "blank" else value % 10
    width = max(140, tens * 16 + ones * 12 + 30)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 70" width="{width}" height="70" data-renderer="base_ten_blocks">']
    for i in range(tens):
        parts.append(f'<rect x="{10 + i * 14}" y="10" width="10" height="50" fill="{t["primary"]}" stroke="#FFFFFF" stroke-width="0.8" />')
    ox = 16 + tens * 14
    for j in range(ones):
        parts.append(f'<rect x="{ox + j * 11}" y="50" width="9" height="9" fill="{t["secondary"]}" />')
    parts.append("</svg>")
    return "".join(parts)


def render_play_money(params: Dict[str, Any], mode: str = "show", theme: Dict[str, str] | None = None) -> str:
    t = _t(theme)
    notes: List[int] = list(params.get("notes") or [10, 1])
    width = max(120, len(notes) * 48 + 16)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 44" width="{width}" height="44" data-renderer="play_money">']
    for i, val in enumerate(notes):
        x = 8 + i * 48
        lbl = "" if mode == "blank" else str(val)
        parts.append(f'<rect x="{x}" y="8" width="42" height="28" rx="4" fill="{t["surface"]}" stroke="{t["secondary"]}" stroke-width="1.5" />')
        parts.append(f'<text x="{x + 21}" y="26" text-anchor="middle" font-size="11" font-weight="700" fill="{t["ink"]}">{lbl}</text>')
    parts.append("</svg>")
    return "".join(parts)


def render_analog_clock(params: Dict[str, Any], mode: str = "show", theme: Dict[str, str] | None = None) -> str:
    import math

    t = _t(theme)
    hr = int(params.get("hour", 3)) % 12
    mn = int(params.get("minute", 0)) % 60
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="100" height="100" data-renderer="analog_clock">']
    parts.append(f'<circle cx="50" cy="50" r="42" fill="#FFFFFF" stroke="{t["primary"]}" stroke-width="3" />')
    if mode != "blank":
        ma = math.radians(mn * 6 - 90)
        ha = math.radians((hr + mn / 60.0) * 30 - 90)
        parts.append(f'<line x1="50" y1="50" x2="{50 + 22 * math.cos(ha):.1f}" y2="{50 + 22 * math.sin(ha):.1f}" stroke="{t["ink"]}" stroke-width="3.5" stroke-linecap="round" />')
        parts.append(f'<line x1="50" y1="50" x2="{50 + 32 * math.cos(ma):.1f}" y2="{50 + 32 * math.sin(ma):.1f}" stroke="{t["accent"]}" stroke-width="2" stroke-linecap="round" />')
    parts.append(f'<circle cx="50" cy="50" r="3" fill="{t["ink"]}" />')
    parts.append("</svg>")
    return "".join(parts)


def render_basic_shapes(params: Dict[str, Any], mode: str = "show", theme: Dict[str, str] | None = None) -> str:
    t = _t(theme)
    shape = str(params.get("shape", "circle")).lower()
    fill = "none" if mode == "blank" else t["secondary"]
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 90 90" width="90" height="90" data-renderer="basic_shapes">']
    if shape == "square":
        parts.append(f'<rect x="18" y="18" width="54" height="54" fill="{fill}" stroke="{t["ink"]}" stroke-width="2" />')
    elif shape == "triangle":
        parts.append(f'<polygon points="45,14 76,74 14,74" fill="{fill}" stroke="{t["ink"]}" stroke-width="2" />')
    else:
        parts.append(f'<circle cx="45" cy="45" r="30" fill="{fill}" stroke="{t["ink"]}" stroke-width="2" />')
    parts.append("</svg>")
    return "".join(parts)


def render_fractions(params: Dict[str, Any], mode: str = "show", theme: Dict[str, str] | None = None) -> str:
    t = _t(theme)
    num = int(params.get("numerator", 1))
    den = max(1, int(params.get("denominator", 4)))
    shaded = 0 if mode == "blank" else min(den, num)
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 42" width="180" height="42" data-renderer="fractions">']
    w = 160 / den
    for i in range(den):
        fill = t["accent"] if i < shaded else "#FFFFFF"
        parts.append(f'<rect x="{10 + i * w:.1f}" y="8" width="{w:.1f}" height="26" fill="{fill}" stroke="{t["ink"]}" stroke-width="1.5" />')
    parts.append("</svg>")
    return "".join(parts)


def render_bar_graph(params: Dict[str, Any], mode: str = "show", theme: Dict[str, str] | None = None) -> str:
    t = _t(theme)
    values = list(params.get("values") or [3, 5, 2])
    m = max(1, max(values))
    width = max(120, len(values) * 32 + 24)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 90" width="{width}" height="90" data-renderer="bar_graph">']
    parts.append(f'<line x1="12" y1="76" x2="{width - 12}" y2="76" stroke="{t["ink"]}" stroke-width="1.5" />')
    for i, v in enumerate(values):
        bh = 0 if mode == "blank" else int((v / m) * 60)
        parts.append(f'<rect x="{18 + i * 32}" y="{76 - bh}" width="20" height="{bh}" fill="{t["primary"]}" />')
    parts.append("</svg>")
    return "".join(parts)


def render_pictograph(params: Dict[str, Any], mode: str = "show", theme: Dict[str, str] | None = None) -> str:
    t = _t(theme)
    rows = list(params.get("rows") or [2, 4])
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 {max(40, len(rows) * 24 + 12)}" width="180" height="{max(40, len(rows) * 24 + 12)}" data-renderer="pictograph">']
    for r_idx, cnt in enumerate(rows):
        y = 18 + r_idx * 24
        draw = 0 if mode == "blank" else int(cnt)
        for j in range(draw):
            parts.append(f'<circle cx="{20 + j * 18}" cy="{y}" r="6" fill="{t["secondary"]}" />')
    parts.append("</svg>")
    return "".join(parts)


def render_tally_marks(params: Dict[str, Any], mode: str = "show", theme: Dict[str, str] | None = None) -> str:
    t = _t(theme)
    count = 0 if mode == "blank" else max(0, int(params.get("value", 5)))
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {max(80, count * 10 + 20)} 44" width="{max(80, count * 10 + 20)}" height="44" data-renderer="tally_marks">']
    for i in range(count):
        g, rem = i // 5, i % 5
        gx = 12 + g * 38
        if rem < 4:
            x = gx + rem * 7
            parts.append(f'<line x1="{x}" y1="10" x2="{x}" y2="34" stroke="{t["ink"]}" stroke-width="2" />')
        else:
            parts.append(f'<line x1="{gx - 3}" y1="30" x2="{gx + 25}" y2="14" stroke="{t["accent"]}" stroke-width="2" />')
    parts.append("</svg>")
    return "".join(parts)


def render_calendar(params: Dict[str, Any], mode: str = "show", theme: Dict[str, str] | None = None) -> str:
    t = _t(theme)
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 156 120" width="156" height="120" data-renderer="calendar">']
    parts.append(f'<rect x="8" y="8" width="140" height="20" fill="{t["primary"]}" />')
    for d in range(28):
        r, c = d // 7, d % 7
        x, y = 8 + c * 20, 28 + r * 20
        parts.append(f'<rect x="{x}" y="{y}" width="20" height="20" fill="#FFFFFF" stroke="{t["muted"]}" stroke-width="0.8" />')
        if mode != "blank":
            parts.append(f'<text x="{x + 10}" y="{y + 13}" text-anchor="middle" font-size="8" fill="{t["ink"]}">{d + 1}</text>')
    parts.append("</svg>")
    return "".join(parts)


def render_ruler(params: Dict[str, Any], mode: str = "show", theme: Dict[str, str] | None = None) -> str:
    t = _t(theme)
    length = max(5, int(params.get("length", 10)))
    width = length * 20 + 20
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 42" width="{width}" height="42" data-renderer="ruler">']
    parts.append(f'<rect x="10" y="10" width="{width - 20}" height="24" fill="{t["surface"]}" stroke="{t["ink"]}" stroke-width="1.5" />')
    for i in range(length + 1):
        x = 10 + i * 20
        parts.append(f'<line x1="{x}" y1="10" x2="{x}" y2="20" stroke="{t["ink"]}" stroke-width="1.2" />')
        if mode != "blank":
            parts.append(f'<text x="{x}" y="31" text-anchor="middle" font-size="8" fill="{t["ink"]}">{i}</text>')
    parts.append("</svg>")
    return "".join(parts)


def render_grid_array(params: Dict[str, Any], mode: str = "show", theme: Dict[str, str] | None = None) -> str:
    t = _t(theme)
    rows = max(1, int(params.get("rows", 2)))
    cols = max(1, int(params.get("cols", 3)))
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {cols * 20 + 16} {rows * 20 + 16}" width="{cols * 20 + 16}" height="{rows * 20 + 16}" data-renderer="grid_array">']
    if mode != "blank":
        for r in range(rows):
            for c in range(cols):
                parts.append(f'<circle cx="{18 + c * 20}" cy="{18 + r * 20}" r="6" fill="{t["primary"]}" />')
    parts.append("</svg>")
    return "".join(parts)


def render_pattern_strip(params: Dict[str, Any], mode: str = "show", theme: Dict[str, str] | None = None) -> str:
    t = _t(theme)
    items = list(params.get("items") or ["circle", "square", "circle", "square"])
    width = max(120, len(items) * 28 + 16)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 40" width="{width}" height="40" data-renderer="pattern_strip">']
    for i, kind in enumerate(items):
        cx = 22 + i * 28
        if mode == "blank" and i == len(items) - 1:
            parts.append(f'<rect x="{cx - 9}" y="11" width="18" height="18" fill="none" stroke="{t["muted"]}" stroke-dasharray="3 2" />')
        elif kind == "square":
            parts.append(f'<rect x="{cx - 8}" y="12" width="16" height="16" fill="{t["secondary"]}" />')
        else:
            parts.append(f'<circle cx="{cx}" cy="20" r="8" fill="{t["accent"]}" />')
    parts.append("</svg>")
    return "".join(parts)


RENDERERS: Dict[str, Callable[[Dict[str, Any], str, Dict[str, str] | None], str]] = {
    "spike_abacus": render_spike_abacus,
    "bead_groups": render_bead_groups,
    "ten_frame": render_ten_frame,
    "number_line": render_number_line,
    "hundred_chart": render_hundred_chart,
    "base_ten_blocks": render_base_ten_blocks,
    "play_money": render_play_money,
    "analog_clock": render_analog_clock,
    "basic_shapes": render_basic_shapes,
    "fractions": render_fractions,
    "bar_graph": render_bar_graph,
    "pictograph": render_pictograph,
    "tally_marks": render_tally_marks,
    "calendar": render_calendar,
    "ruler": render_ruler,
    "grid_array": render_grid_array,
    "pattern_strip": render_pattern_strip,
}


def render_procedural_svg(name: str, params: Dict[str, Any], mode: str = "show", theme: Dict[str, str] | None = None) -> str:
    fn = RENDERERS.get(name)
    if fn is None:
        raise ValueError(f"Unknown procedural renderer: {name}")
    return fn(params, mode, theme)
