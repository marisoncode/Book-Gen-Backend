"""Deterministic vector SVG components modeled on MIWAY reference workbooks.

Provides fixed-size, print-ready SVGs so page heights stay predictable and
counts/labels are always 100% exact (never hallucinated by an LLM):
  - 5-icon pencil / habit / hat / Bloom's header strip
  - [[abacus:T:O]] or [[abacus:blank:38]]
  - [[numberline:start:end:mark]]
  - [[hundredchart:start:end:blank1,blank2,...]]
  - [[beads:tens:ones]]
  - [[wordtrain:item1|item2|item3]]
"""
from __future__ import annotations

import html
import re
from typing import List, Optional, Tuple


_HABITS: List[Tuple[str, str, str]] = [
    ("H1", "I am in\ncharge", "#DC2626"),
    ("H2", "Have a\nplan", "#DB2777"),
    ("H3", "Work first,\nthen play", "#B45309"),
    ("H4", "Everyone\ncan win", "#0F766E"),
    ("H5", "Listen\nbefore talk", "#7C3AED"),
    ("H6", "Together is\nbetter", "#16A34A"),
    ("H7", "Balance\nfeels best", "#1D4ED8"),
]

_HATS: List[Tuple[str, str, str]] = [
    ("White hat", "#F8FAFC", "#475569"),
    ("Red hat", "#EF4444", "#B91C1C"),
    ("Yellow hat", "#FACC15", "#CA8A04"),
    ("Black hat", "#334155", "#0F172A"),
    ("Green hat", "#22C55E", "#15803D"),
    ("Blue hat", "#3B82F6", "#1D4ED8"),
]

_BLOOMS = ["Remember", "Understand", "Apply", "Analyse", "Evaluate", "Create"]

_SMARTS: List[Tuple[str, str]] = [
    ("Word smart", "Aa"),
    ("Logic smart", "123"),
    ("Music smart", "♪"),
    ("Picture smart", "◈"),
    ("People smart", "☺"),
    ("Self smart", "★"),
    ("Nature smart", "✿"),
]


def _esc(val: str) -> str:
    return html.escape(str(val or ""), quote=True)


HEADER_STRIP_STYLES = (
    "pencil",
    "ruler",
    "abacus",
    "leaf_vine",
    "scroll_ribbon",
    "logic_blocks",
)


def resolve_header_strip_style(subject: str = "", style_override: str = "auto", book_id: str = "") -> str:
    """Chooses a distinct 5-badge header motif matching the book's subject (or explicit user override)."""
    ov = (style_override or "auto").strip().lower()
    if ov == "none":
        return "none"
    if ov in HEADER_STRIP_STYLES:
        return ov
    subj_low = (subject or "").lower()
    if "abacus" in subj_low or "mental math" in subj_low:
        return "abacus"
    if any(k in subj_low for k in ("math", "arith", "geom", "algebra", "calc", "number")):
        return "ruler"
    if any(k in subj_low for k in ("sci", "evs", "bio", "phys", "chem", "nature", "env")):
        return "leaf_vine"
    if any(k in subj_low for k in ("tamil", "hindi", "history", "geo", "social", "lit", "sanskrit")):
        return "scroll_ribbon"
    if any(k in subj_low for k in ("aptitude", "reason", "logic", "coding", "computer", "tech", "stem")):
        return "logic_blocks"
    if any(k in subj_low for k in ("english", "grammar", "phonics", "writing", "handwriting", "lang")):
        return "pencil"
    # General subjects: deterministically vary motif per book_id so different books get distinct strips
    if book_id:
        import zlib
        return HEADER_STRIP_STYLES[zlib.crc32(book_id.encode("utf-8")) % len(HEADER_STRIP_STYLES)]
    return "pencil"


def _strip_frame_svg(motif: str, primary: str, secondary: str) -> str:
    """Returns the decorative SVG backdrop (viewBox 0 0 314 60) behind the 5 pedagogy circles."""
    if motif == "ruler":
        ticks = "".join(
            f'<line x1="{x}" y1="31" x2="{x}" y2="36" stroke="#1E40AF" stroke-width="1.2"/>'
            for x in range(22, 294, 12)
        ) + "".join(
            f'<line x1="{x}" y1="12" x2="{x}" y2="16" stroke="#1E40AF" stroke-width="1.0" opacity="0.65"/>'
            for x in range(22, 294, 18)
        )
        return (
            '<rect x="4" y="11" width="298" height="26" rx="5" fill="#DBEAFE" stroke="#1E3A8A" stroke-width="1.6"/>'
            '<circle cx="13" cy="24" r="3" fill="#FFFFFF" stroke="#1E3A8A" stroke-width="1.2"/>'
            f'<line x1="20" y1="16" x2="296" y2="16" stroke="{primary}" stroke-width="1.2" opacity="0.25"/>'
            + ticks
        )
    if motif == "abacus":
        return (
            '<rect x="4" y="10" width="298" height="28" rx="6" fill="#FFFBEB" stroke="#92400E" stroke-width="1.8"/>'
            '<rect x="4" y="10" width="14" height="28" rx="4" fill="#B45309" stroke="#78350F" stroke-width="1.4"/>'
            '<rect x="288" y="10" width="14" height="28" rx="4" fill="#B45309" stroke="#78350F" stroke-width="1.4"/>'
            '<line x1="18" y1="18" x2="288" y2="18" stroke="#92400E" stroke-width="1.6"/>'
            '<line x1="18" y1="30" x2="288" y2="30" stroke="#92400E" stroke-width="1.6"/>'
            '<circle cx="22" cy="18" r="3.4" fill="#EF4444" stroke="#7F1D1D" stroke-width="0.9"/>'
            '<circle cx="22" cy="30" r="3.4" fill="#3B82F6" stroke="#1E3A8A" stroke-width="0.9"/>'
            '<circle cx="282" cy="18" r="3.4" fill="#22C55E" stroke="#14532D" stroke-width="0.9"/>'
            '<circle cx="282" cy="30" r="3.4" fill="#F59E0B" stroke="#78350F" stroke-width="0.9"/>'
            '<rect x="18" y="14" width="270" height="20" rx="10" fill="#FEF3C7" opacity="0.55"/>'
        )
    if motif == "leaf_vine":
        return (
            '<path d="M 10 24 C 45 14, 95 34, 150 24 C 205 14, 255 34, 294 24" fill="none" stroke="#16A34A" stroke-width="3.2" stroke-linecap="round"/>'
            '<rect x="14" y="15" width="272" height="18" rx="9" fill="#DCFCE7" stroke="#15803D" stroke-width="1.4"/>'
            '<path d="M 14 24 C 2 18, 2 10, 12 10 C 18 10, 20 18, 14 24 Z" fill="#22C55E" stroke="#14532D" stroke-width="1.2"/>'
            '<path d="M 14 24 C 3 30, 3 38, 13 37 C 18 36, 20 29, 14 24 Z" fill="#4ADE80" stroke="#14532D" stroke-width="1.2"/>'
            '<path d="M 286 24 C 294 12, 308 13, 310 22 C 304 26, 293 26, 286 24 Z" fill="#22C55E" stroke="#14532D" stroke-width="1.2"/>'
            '<path d="M 286 24 C 293 36, 305 36, 307 28 C 300 24, 292 24, 286 24 Z" fill="#4ADE80" stroke="#14532D" stroke-width="1.2"/>'
        )
    if motif == "scroll_ribbon":
        return (
            f'<polygon points="274,12 310,12 299,24 310,36 274,36" fill="{secondary}35" stroke="{secondary}" stroke-width="1.5" stroke-linejoin="round"/>'
            '<rect x="12" y="12" width="272" height="24" rx="2" fill="#FEF9E7" stroke="#92400E" stroke-width="1.5"/>'
            f'<line x1="18" y1="16" x2="282" y2="16" stroke="{primary}" stroke-width="1.1" opacity="0.45"/>'
            f'<line x1="18" y1="32" x2="282" y2="32" stroke="{primary}" stroke-width="1.1" opacity="0.45"/>'
            '<rect x="4" y="8" width="12" height="32" rx="6" fill="#FDE68A" stroke="#92400E" stroke-width="1.6"/>'
            '<path d="M 8 14 A 2 2 0 1 1 12 14" fill="none" stroke="#92400E" stroke-width="1.1"/>'
        )
    if motif == "logic_blocks":
        return (
            f'<rect x="14" y="12" width="278" height="24" rx="7" fill="#EEF2FF" stroke="{primary}" stroke-width="1.6"/>'
            f'<circle cx="9" cy="24" r="5" fill="{secondary}" stroke="#1E1B4B" stroke-width="1.3"/>'
            '<line x1="14" y1="24" x2="24" y2="24" stroke="#1E1B4B" stroke-width="1.4"/>'
            f'<rect x="292" y="17" width="16" height="14" rx="4" fill="{primary}" stroke="#1E1B4B" stroke-width="1.3"/>'
            '<circle cx="300" cy="24" r="2.6" fill="#FFFFFF"/>'
            f'<line x1="20" y1="18" x2="286" y2="18" stroke="{primary}" stroke-width="1.2" stroke-dasharray="6,4" opacity="0.4"/>'
            f'<line x1="20" y1="30" x2="286" y2="30" stroke="{secondary}" stroke-width="1.2" stroke-dasharray="6,4" opacity="0.45"/>'
        )
    # Default: pencil
    return (
        '<rect x="2" y="13" width="14" height="22" rx="4" fill="#F9A8D4" stroke="#1E1B4B" stroke-width="1.6"/>'
        '<rect x="13" y="13" width="6" height="22" fill="#CBD5E1" stroke="#1E1B4B" stroke-width="1.4"/>'
        '<rect x="19" y="13" width="265" height="22" fill="#FEF3C7" stroke="#1E1B4B" stroke-width="1.6"/>'
        '<line x1="19" y1="20" x2="284" y2="20" stroke="#FDE68A" stroke-width="2"/>'
        '<polygon points="284,13 310,24 284,35" fill="#FDE68A" stroke="#1E1B4B" stroke-width="1.6" stroke-linejoin="round"/>'
        '<polygon points="301,20.2 310,24 301,27.8" fill="#1E1B4B"/>'
    )


def render_habit_pencil_strip_svg(
    page_number: int,
    subject: str = "",
    primary: str = "#1B7F5C",
    secondary: str = "#F59E0B",
    strip_style: str = "auto",
    book_id: str = "",
) -> str:
    """Compact 5-circle pedagogy header strip with subject/book-distinct outer motif (fixed 74mm x 14mm footprint)."""
    motif = resolve_header_strip_style(subject=subject, style_override=strip_style, book_id=book_id)
    if motif == "none":
        return ""

    idx = max(0, int(page_number or 1) - 1)
    subj_low = (subject or "").lower()
    if any(k in subj_low for k in ("math", "abacus")):
        mode_lbl, mode_sym = "Senses", "◎"
    elif any(k in subj_low for k in ("english", "tamil", "hindi", "lang")):
        mode_lbl, mode_sym = "Hearing", "♫"
    elif any(k in subj_low for k in ("sci", "evs", "bio", "phys", "chem")):
        mode_lbl, mode_sym = "Seeing", "◉"
    else:
        mode_lbl, mode_sym = "Doing", "✦"

    smart_lbl, smart_sym = _SMARTS[idx % len(_SMARTS)]
    h_code, h_lbl, h_clr = _HABITS[idx % len(_HABITS)]
    hat_lbl, hat_fill, hat_stroke = _HATS[idx % len(_HATS)]
    bloom_lbl = _BLOOMS[min(len(_BLOOMS) - 1, idx % len(_BLOOMS))]

    h_line1 = h_lbl.split("\n")[0]
    h_line2 = h_lbl.split("\n")[1] if "\n" in h_lbl else ""
    smart_short = smart_lbl.replace(" smart", "")

    frame_svg = _strip_frame_svg(motif, primary=primary, secondary=secondary)

    # 5 circles centered at x=44,97,150,203,256 over the selected motif backdrop
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 314 60" '
        f'style="width:74mm;height:14mm;flex-shrink:0;display:block;" aria-label="MIWAY {motif} strip">'
        + frame_svg +
        # Circle 1: Smart
        '<circle cx="44" cy="24" r="19" fill="#FFFFFF" stroke="#1E1B4B" stroke-width="1.8"/>'
        f'<text x="44" y="29" text-anchor="middle" font-size="13" font-weight="800" fill="#1E1B4B">{_esc(smart_sym)}</text>'
        f'<text x="44" y="51" text-anchor="middle" font-size="7.2" font-weight="700" fill="#1E1B4B">{_esc(smart_short)}</text>'
        '<text x="44" y="58" text-anchor="middle" font-size="6.4" font-weight="600" fill="#475569">smart</text>'
        # Circle 2: Habit
        f'<circle cx="97" cy="24" r="19" fill="{h_clr}" stroke="#FFFFFF" stroke-width="2"/>'
        f'<circle cx="97" cy="24" r="19" fill="none" stroke="{h_clr}" stroke-width="1.2"/>'
        f'<text x="97" y="29" text-anchor="middle" font-size="13" font-weight="800" fill="#FFFFFF">{_esc(h_code)}</text>'
        f'<text x="97" y="51" text-anchor="middle" font-size="6.8" font-weight="700" fill="#1E1B4B">{_esc(h_line1)}</text>'
        f'<text x="97" y="58" text-anchor="middle" font-size="6.3" font-weight="600" fill="#475569">{_esc(h_line2)}</text>'
        # Circle 3: Thinking Hat
        f'<circle cx="150" cy="24" r="19" fill="#FFFFFF" stroke="{hat_stroke}" stroke-width="2"/>'
        f'<ellipse cx="150" cy="28" rx="11" ry="4" fill="{hat_fill}" stroke="{hat_stroke}" stroke-width="1.2"/>'
        f'<path d="M142 27 C142 17, 158 17, 158 27 Z" fill="{hat_fill}" stroke="{hat_stroke}" stroke-width="1.2"/>'
        f'<text x="150" y="51" text-anchor="middle" font-size="6.8" font-weight="700" fill="#1E1B4B">{_esc(hat_lbl)}</text>'
        # Circle 4: Mode / Sense
        f'<circle cx="203" cy="24" r="19" fill="#FFFFFF" stroke="{primary}" stroke-width="1.8"/>'
        f'<text x="203" y="29.5" text-anchor="middle" font-size="14" font-weight="800" fill="{primary}">{_esc(mode_sym)}</text>'
        f'<text x="203" y="51" text-anchor="middle" font-size="6.8" font-weight="700" fill="#1E1B4B">{_esc(mode_lbl)}</text>'
        # Circle 5: Bloom's Triangle
        f'<circle cx="256" cy="24" r="19" fill="#FFFFFF" stroke="{secondary}" stroke-width="1.8"/>'
        f'<polygon points="256,11 244,33 268,33" fill="{secondary}22" stroke="{secondary}" stroke-width="1.5" stroke-linejoin="round"/>'
        '<line x1="248" y1="26" x2="264" y2="26" stroke="#64748B" stroke-width="1"/>'
        '<line x1="252" y1="19" x2="260" y2="19" stroke="#64748B" stroke-width="1"/>'
        f'<text x="256" y="51" text-anchor="middle" font-size="6.8" font-weight="700" fill="#1E1B4B">{_esc(bloom_lbl)}</text>'
        '</svg>'
    )
    return svg


def render_abacus_svg(tens: int, ones: int, *, blank: bool = False, label: Optional[str] = None) -> str:
    """Renders an exact T/O spike abacus (0..9 beads per spike) with fixed 28mm x 34mm size."""
    t = max(0, min(9, int(tens)))
    o = max(0, min(9, int(ones)))
    title_html = (
        f'<div style="font-size:14pt;font-weight:800;color:#1E1B4B;margin-bottom:1mm;">{_esc(label)}</div>'
        if label else ""
    )
    beads_svg = []
    if not blank:
        for i in range(t):
            cy = 78 - i * 7.2
            beads_svg.append(f'<ellipse cx="30" cy="{cy:.1f}" rx="10" ry="3.4" fill="#F87171" stroke="#B91C1C" stroke-width="1"/>')
        for i in range(o):
            cy = 78 - i * 7.2
            beads_svg.append(f'<ellipse cx="70" cy="{cy:.1f}" rx="10" ry="3.4" fill="#60A5FA" stroke="#1D4ED8" stroke-width="1"/>')
    box_html = (
        '<div style="width:14mm;height:9mm;border:1.8px solid #1E40AF;border-radius:6px;background:#FFFFFF;margin:1.5mm auto 0;"></div>'
        if not blank else ""
    )
    return (
        '<div style="display:inline-flex;flex-direction:column;align-items:center;padding:2.5mm 3mm;'
        'border:1px solid #E2E8F0;border-radius:10px;background:#FFFCF5;">'
        f'{title_html}'
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" style="width:26mm;height:28mm;">'
        '<rect x="28.5" y="10" width="3" height="72" rx="1.5" fill="#92400E"/>'
        '<rect x="68.5" y="10" width="3" height="72" rx="1.5" fill="#92400E"/>'
        + "".join(beads_svg)
        + '<rect x="10" y="82" width="80" height="10" rx="3" fill="#92400E"/>'
        '<text x="30" y="89.5" text-anchor="middle" font-size="6.5" font-weight="800" fill="#FFFFFF">T</text>'
        '<text x="70" y="89.5" text-anchor="middle" font-size="6.5" font-weight="800" fill="#FFFFFF">O</text>'
        '</svg>'
        f'{box_html}</div>'
    )


def render_number_line_svg(start: int, end: int, mark: Optional[int] = None) -> str:
    """Renders an exact horizontal number line with arrow tips, ticks, labels, and optional dot marker."""
    s = int(start)
    e = int(end)
    if e <= s:
        e = s + 10
    steps = e - s
    if steps > 15:
        e = s + 15
        steps = 15
    x0, x1 = 38.0, 562.0
    dx = (x1 - x0) / steps
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 56" style="width:100%;height:15mm;display:block;">',
        '<line x1="16" y1="22" x2="584" y2="22" stroke="#1E1B4B" stroke-width="2.2"/>',
        '<polygon points="10,22 20,17 20,27" fill="#1E1B4B"/>',
        '<polygon points="590,22 580,17 580,27" fill="#1E1B4B"/>',
    ]
    for i in range(steps + 1):
        x = x0 + i * dx
        val = s + i
        parts.append(f'<line x1="{x:.1f}" y1="15" x2="{x:.1f}" y2="29" stroke="#1E1B4B" stroke-width="1.8"/>')
        parts.append(f'<text x="{x:.1f}" y="46" text-anchor="middle" font-size="13" font-weight="700" fill="#1E1B4B">{val}</text>')
        if mark is not None and val == mark:
            parts.append(f'<circle cx="{x:.1f}" cy="22" r="5.5" fill="#EA580C" stroke="#FFFFFF" stroke-width="1.5"/>')
    parts.append("</svg>")
    return "".join(parts)


def render_hundred_chart_html(start: int = 1, end: int = 100, blanks: Optional[set[int]] = None) -> str:
    """Renders a crisp 10-column number grid with optional rounded blank cells."""
    s = max(1, int(start))
    e = min(100, max(s, int(end)))
    blanks = blanks or set()
    cells = []
    for n in range(s, e + 1):
        if n in blanks:
            cells.append(
                '<div style="border:1px solid #CBD5E1;height:10mm;display:flex;align-items:center;justify-content:center;background:#FFFFFF;">'
                '<span style="width:8mm;height:7mm;border:1.6px solid #2563EB;border-radius:5px;display:inline-block;"></span></div>'
            )
        else:
            cells.append(
                f'<div style="border:1px solid #CBD5E1;height:10mm;display:flex;align-items:center;justify-content:center;'
                f'font-size:11pt;font-weight:700;color:#1E1B4B;background:#FFFFFF;">{n}</div>'
            )
    return (
        '<div style="display:grid;grid-template-columns:repeat(10,1fr);border:1.5px solid #94A3B8;'
        'border-radius:8px;overflow:hidden;width:100%;margin:2mm 0;">'
        + "".join(cells)
        + "</div>"
    )


def render_beads_group_svg(tens: int, ones: int) -> str:
    """Renders exact bead necklaces of 10 + loose beads for place-value activities."""
    t = max(0, min(9, int(tens)))
    o = max(0, min(9, int(ones)))
    parts = ['<div style="display:flex;flex-wrap:wrap;align-items:center;gap:2.5mm;margin:1.5mm 0;">']
    for _ in range(t):
        dots = []
        import math
        for k in range(10):
            ang = 2 * math.pi * k / 10
            cx = 16 + 11 * math.cos(ang)
            cy = 16 + 11 * math.sin(ang)
            dots.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3.4" fill="#38BDF8" stroke="#0369A1" stroke-width="0.9"/>')
        parts.append(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" style="width:10mm;height:10mm;">'
            + "".join(dots)
            + "</svg>"
        )
    if o > 0:
        loose_w = max(14, o * 10 + 4)
        loose = [
            f'<circle cx="{6 + i * 10}" cy="7" r="3.5" fill="#38BDF8" stroke="#0369A1" stroke-width="0.9"/>'
            for i in range(o)
        ]
        parts.append(
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {loose_w} 14" style="height:5mm;width:{loose_w * 0.35:.1f}mm;">'
            + "".join(loose)
            + "</svg>"
        )
    parts.append("</div>")
    return "".join(parts)


def render_word_train_html(items: List[str], primary: str = "#1B7F5C", secondary: str = "#F59E0B") -> str:
    """Renders a cheerful Word Train strip with engine + word carriages."""
    clean_items = [it.strip() for it in items if it.strip()][:6]
    if not clean_items:
        return ""
    carriages = []
    for it in clean_items:
        carriages.append(
            f'<div style="position:relative;border:1.8px solid {primary};border-radius:8px;background:#FFFFFF;'
            f'padding:1.8mm 3.5mm;font-size:10.5pt;font-weight:700;color:#1E1B4B;white-space:nowrap;">'
            f'{_esc(it)}'
            '<span style="position:absolute;bottom:-2.2mm;left:3mm;width:3.6mm;height:3.6mm;border-radius:50%;'
            'background:#475569;border:1px solid #FFFFFF;"></span>'
            '<span style="position:absolute;bottom:-2.2mm;right:3mm;width:3.6mm;height:3.6mm;border-radius:50%;'
            'background:#475569;border:1px solid #FFFFFF;"></span>'
            '</div>'
            '<span style="width:2.5mm;height:0;border-top:2px solid #1E1B4B;display:inline-block;"></span>'
        )
    engine = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 42 30" style="width:12mm;height:9mm;flex-shrink:0;">'
        '<rect x="4" y="8" width="18" height="16" rx="2" fill="#2563EB"/>'
        '<rect x="18" y="13" width="18" height="11" rx="2" fill="#DC2626"/>'
        '<rect x="29" y="6" width="5" height="7" fill="#1E1B4B"/>'
        '<polygon points="36,18 41,24 36,24" fill="#F59E0B"/>'
        '<circle cx="11" cy="25" r="4" fill="#1E1B4B" stroke="#CBD5E1" stroke-width="1"/>'
        '<circle cx="29" cy="25" r="4" fill="#1E1B4B" stroke="#CBD5E1" stroke-width="1"/>'
        '</svg>'
    )
    return (
        '<div style="display:flex;align-items:center;justify-content:center;flex-wrap:wrap;gap:0.8mm;'
        'padding:1.5mm 0 3.5mm 0;width:100%;">'
        f'<div style="font-size:8pt;font-weight:800;color:{secondary};width:100%;margin-bottom:1mm;">Word Train</div>'
        + "".join(carriages)
        + engine
        + "</div>"
    )


def render_ten_frame_svg(count: int, primary: str = "#2563EB") -> str:
    """Renders an exact 2x5 ten-frame with filled dots (0..10)."""
    n = max(0, min(10, int(count)))
    cells = []
    for i in range(10):
        col = i % 5
        row = i // 5
        x = 6 + col * 36
        y = 6 + row * 36
        cells.append(f'<rect x="{x}" y="{y}" width="34" height="34" rx="4" fill="#FFFFFF" stroke="#1E1B4B" stroke-width="1.6"/>')
        if i < n:
            cells.append(f'<circle cx="{x + 17}" cy="{y + 17}" r="11" fill="{primary}" stroke="#1E1B4B" stroke-width="1"/>')
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 194 84" '
        'style="width:52mm;height:22mm;display:inline-block;vertical-align:middle;">'
        + "".join(cells)
        + "</svg>"
    )


def render_skip_count_svg(step: int, start: int = 0, count: int = 6, primary: str = "#0D9488", secondary: str = "#F59E0B") -> str:
    """Renders exact stepping stones with curved hop arcs labeled +step."""
    st = max(1, min(20, int(step)))
    s = int(start)
    cnt = max(3, min(8, int(count)))
    w = cnt * 82 + 20
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} 86" style="width:100%;max-height:22mm;display:block;">']
    for i in range(cnt):
        cx = 50 + i * 82
        val = s + i * st
        if i < cnt - 1:
            nx = 50 + (i + 1) * 82
            mx = (cx + nx) / 2
            parts.append(f'<path d="M {cx + 12} 36 Q {mx} 8 {nx - 12} 36" fill="none" stroke="{secondary}" stroke-width="2" stroke-dasharray="4,3"/>')
            parts.append(f'<text x="{mx}" y="18" text-anchor="middle" font-size="11" font-weight="800" fill="#B45309">+{st}</text>')
        parts.append(f'<ellipse cx="{cx}" cy="58" rx="30" ry="18" fill="#E0F2FE" stroke="{primary}" stroke-width="2.2"/>')
        parts.append(f'<text x="{cx}" y="63" text-anchor="middle" font-size="15" font-weight="800" fill="#1E1B4B">{val}</text>')
    parts.append("</svg>")
    return "".join(parts)


def render_compare_box_html(left: str, right: str, primary: str = "#1D4ED8") -> str:
    """Renders a crisp comparison strip: [left] ( ) [right] for <, >, or =."""
    return (
        '<div style="display:inline-flex;align-items:center;gap:3.5mm;margin:1.5mm 3mm 1.5mm 0;'
        'padding:1.5mm 3mm;border-radius:10px;background:#F8FAFC;border:1px solid #E2E8F0;">'
        f'<span style="min-width:12mm;text-align:center;padding:1.2mm 2.5mm;border-radius:8px;background:#FFFFFF;'
        f'border:1.8px solid {primary};font-size:13pt;font-weight:800;color:#1E1B4B;">{_esc(left)}</span>'
        '<span style="width:9mm;height:9mm;border-radius:50%;border:2px dashed #64748B;background:#FFFFFF;display:inline-block;"></span>'
        f'<span style="min-width:12mm;text-align:center;padding:1.2mm 2.5mm;border-radius:8px;background:#FFFFFF;'
        f'border:1.8px solid {primary};font-size:13pt;font-weight:800;color:#1E1B4B;">{_esc(right)}</span>'
        '</div>'
    )


def expand_workbook_shortcodes(raw_html: str, primary: str = "#1B7F5C", secondary: str = "#F59E0B") -> str:
    """Replaces deterministic [[widget:...]] shortcodes with exact, fixed-size vector SVGs."""
    def _abacus(m: re.Match) -> str:
        arg = m.group(1).strip().lower()
        if arg.startswith("blank:"):
            num = arg.split(":", 1)[1].strip()
            return render_abacus_svg(0, 0, blank=True, label=num)
        if ":" in arg:
            t_s, o_s = arg.split(":", 1)
            return render_abacus_svg(int(t_s), int(o_s))
        val = max(0, min(99, int(arg)))
        return render_abacus_svg(val // 10, val % 10)

    def _numline(m: re.Match) -> str:
        parts = [p.strip() for p in m.group(1).split(":")]
        s = int(parts[0])
        e = int(parts[1]) if len(parts) > 1 else s + 10
        mk = int(parts[2]) if len(parts) > 2 and parts[2].lstrip("-").isdigit() else None
        return render_number_line_svg(s, e, mk)

    def _chart(m: re.Match) -> str:
        parts = [p.strip() for p in m.group(1).split(":")]
        s = int(parts[0]) if parts and parts[0].isdigit() else 1
        e = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 100
        blanks = {int(x.strip()) for x in parts[2].split(",") if x.strip().isdigit()} if len(parts) > 2 else set()
        return render_hundred_chart_html(s, e, blanks)

    def _beads(m: re.Match) -> str:
        parts = [p.strip() for p in m.group(1).split(":")]
        t = int(parts[0]) if parts and parts[0].isdigit() else 0
        o = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
        return render_beads_group_svg(t, o)

    def _train(m: re.Match) -> str:
        items = [x.strip() for x in m.group(1).split("|")]
        return render_word_train_html(items, primary=primary, secondary=secondary)

    def _tenframe(m: re.Match) -> str:
        return render_ten_frame_svg(int(m.group(1).strip()), primary=primary)

    def _skip(m: re.Match) -> str:
        parts = [p.strip() for p in m.group(1).split(":")]
        step = int(parts[0]) if parts else 2
        start = int(parts[1]) if len(parts) > 1 and parts[1].lstrip("-").isdigit() else step
        count = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 6
        return render_skip_count_svg(step, start, count, primary=primary, secondary=secondary)

    def _cmp(m: re.Match) -> str:
        parts = [p.strip() for p in m.group(1).split(":")]
        if len(parts) < 2:
            return m.group(0)
        return render_compare_box_html(parts[0], parts[1], primary=primary)

    out = re.sub(r"\[\[abacus:([a-zA-Z0-9:]+)\]\]", lambda m: _try(m, _abacus), raw_html)
    out = re.sub(r"\[\[numberline:([0-9:\-]+)\]\]", lambda m: _try(m, _numline), out)
    out = re.sub(r"\[\[hundredchart:([0-9:,]+)\]\]", lambda m: _try(m, _chart), out)
    out = re.sub(r"\[\[beads:([0-9:]+)\]\]", lambda m: _try(m, _beads), out)
    out = re.sub(r"\[\[wordtrain:([^\]]+)\]\]", lambda m: _try(m, _train), out)
    out = re.sub(r"\[\[tenframe:([0-9]+)\]\]", lambda m: _try(m, _tenframe), out)
    out = re.sub(r"\[\[skipcount:([0-9:\-]+)\]\]", lambda m: _try(m, _skip), out)
    out = re.sub(r"\[\[compare:([^:\]]+:[^\]]+)\]\]", lambda m: _try(m, _cmp), out)
    return out


def _try(m: re.Match, fn) -> str:
    try:
        return fn(m)
    except Exception:
        return m.group(0)
