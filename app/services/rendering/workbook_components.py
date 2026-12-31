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


def _hex_tint(hex_color: str, white_ratio: float = 0.85) -> str:
    """Blends a hex color toward white so header strips stay harmonious with any custom theme color."""
    h = (hex_color or "#1B7F5C").lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        r = int(round(r * (1.0 - white_ratio) + 255 * white_ratio))
        g = int(round(g * (1.0 - white_ratio) + 255 * white_ratio))
        b = int(round(b * (1.0 - white_ratio) + 255 * white_ratio))
        return f"#{r:02X}{g:02X}{b:02X}"
    except Exception:
        return "#F1F5F9"


def _contrast_ink(hex_color: str) -> str:
    h = (hex_color or "#1B7F5C").lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        return "#0F172A" if (0.299 * r + 0.587 * g + 0.114 * b) / 255.0 > 0.65 else "#FFFFFF"
    except Exception:
        return "#FFFFFF"


def _subject_skills(subject: str) -> List[Tuple[str, str]]:
    """Returns 4 dynamic, kid-friendly skill badges matched to the book's subject (zero hardcoded H1-H7/hats)."""
    s = (subject or "").lower()
    if "abacus" in s or "mental math" in s:
        return [("Beads", "beads"), ("Place", "place"), ("Speed", "bolt"), ("Check", "check")]
    if any(k in s for k in ("math", "arith", "geom", "algebra", "calc", "number")):
        return [("Count", "dots"), ("Model", "shapes"), ("Solve", "calc"), ("Check", "check")]
    if any(k in s for k in ("phys", "chem")):
        return [("Measure", "ruler"), ("Model", "shapes"), ("Test", "flask"), ("Apply", "bulb")]
    if any(k in s for k in ("sci", "evs", "bio", "nature", "env")):
        return [("Observe", "eye"), ("Explore", "leaf"), ("Test", "flask"), ("Explain", "bulb")]
    if any(k in s for k in ("hist", "geo", "social")):
        return [("Story", "book"), ("Map", "pin"), ("Connect", "link"), ("Reflect", "bulb")]
    if any(k in s for k in ("aptitude", "reason", "logic", "coding", "computer", "tech", "stem")):
        return [("Notice", "eye"), ("Pattern", "shapes"), ("Solve", "bolt"), ("Verify", "check")]
    if any(k in s for k in ("english", "grammar", "phonics", "writing", "handwriting", "tamil", "hindi", "lang", "sanskrit", "lit")):
        return [("Listen", "wave"), ("Read", "book"), ("Speak", "chat"), ("Write", "pen")]
    return [("Learn", "book"), ("Explore", "eye"), ("Practice", "pen"), ("Check", "check")]


def _skill_icon_svg(icon: str, cx: float, cy: float, stroke: str) -> str:
    """Minimal geometric vector icon centered at (cx, cy) inside a 19px-radius badge."""
    if icon == "wave":
        return (
            f'<path d="M {cx-6} {cy} C {cx-6} {cy-5}, {cx+6} {cy-5}, {cx+6} {cy}" fill="none" stroke="{stroke}" stroke-width="1.8" stroke-linecap="round"/>'
            f'<path d="M {cx-3} {cy+1} C {cx-3} {cy-2}, {cx+3} {cy-2}, {cx+3} {cy+1}" fill="none" stroke="{stroke}" stroke-width="1.6" stroke-linecap="round"/>'
            f'<circle cx="{cx}" cy="{cy+4}" r="1.8" fill="{stroke}"/>'
        )
    if icon == "book":
        return (
            f'<path d="M {cx-7} {cy-4} L {cx} {cy-2} L {cx+7} {cy-4} L {cx+7} {cy+5} L {cx} {cy+7} L {cx-7} {cy+5} Z" fill="none" stroke="{stroke}" stroke-width="1.6" stroke-linejoin="round"/>'
            f'<line x1="{cx}" y1="{cy-2}" x2="{cx}" y2="{cy+7}" stroke="{stroke}" stroke-width="1.4"/>'
        )
    if icon == "chat":
        return (
            f'<rect x="{cx-7}" y="{cy-5}" width="14" height="9" rx="3.5" fill="none" stroke="{stroke}" stroke-width="1.7"/>'
            f'<path d="M {cx-2} {cy+4} L {cx-5} {cy+7.5} L {cx+1} {cy+4}" fill="none" stroke="{stroke}" stroke-width="1.5" stroke-linejoin="round"/>'
        )
    if icon == "pen":
        return (
            f'<path d="M {cx-6} {cy+6} L {cx-5} {cy+2} L {cx+4} {cy-7} L {cx+7} {cy-4} L {cx-2} {cy+5} Z" fill="none" stroke="{stroke}" stroke-width="1.6" stroke-linejoin="round"/>'
        )
    if icon == "beads":
        return (
            f'<line x1="{cx-7}" y1="{cy-3}" x2="{cx+7}" y2="{cy-3}" stroke="{stroke}" stroke-width="1.4"/>'
            f'<line x1="{cx-7}" y1="{cy+3}" x2="{cx+7}" y2="{cy+3}" stroke="{stroke}" stroke-width="1.4"/>'
            f'<circle cx="{cx-3}" cy="{cy-3}" r="2.4" fill="{stroke}"/>'
            f'<circle cx="{cx+2}" cy="{cy-3}" r="2.4" fill="{stroke}"/>'
            f'<circle cx="{cx+3}" cy="{cy+3}" r="2.4" fill="{stroke}"/>'
        )
    if icon == "place":
        return f'<text x="{cx}" y="{cy+4}" text-anchor="middle" font-size="9.5" font-weight="800" fill="{stroke}">T|O</text>'
    if icon == "dots":
        return (
            f'<circle cx="{cx-4}" cy="{cy-4}" r="2.1" fill="{stroke}"/>'
            f'<circle cx="{cx+4}" cy="{cy-4}" r="2.1" fill="{stroke}"/>'
            f'<circle cx="{cx-4}" cy="{cy+4}" r="2.1" fill="{stroke}"/>'
            f'<circle cx="{cx+4}" cy="{cy+4}" r="2.1" fill="none" stroke="{stroke}" stroke-width="1.6"/>'
        )
    if icon == "shapes":
        return (
            f'<polygon points="{cx-4},{cy-6} {cx-8},{cy+1} {cx},{cy+1}" fill="none" stroke="{stroke}" stroke-width="1.5" stroke-linejoin="round"/>'
            f'<circle cx="{cx+4}" cy="{cy+3}" r="3.6" fill="none" stroke="{stroke}" stroke-width="1.5"/>'
        )
    if icon == "calc":
        return (
            f'<line x1="{cx-5}" y1="{cy-2}" x2="{cx+5}" y2="{cy-2}" stroke="{stroke}" stroke-width="2" stroke-linecap="round"/>'
            f'<line x1="{cx-5}" y1="{cy+3}" x2="{cx+5}" y2="{cy+3}" stroke="{stroke}" stroke-width="2" stroke-linecap="round"/>'
        )
    if icon == "bolt":
        return f'<polygon points="{cx+1},{cy-7} {cx-5},{cy+1} {cx},{cy+1} {cx-1},{cy+7} {cx+5},{cy-1} {cx},{cy-1}" fill="{stroke}"/>'
    if icon == "eye":
        return (
            f'<path d="M {cx-7} {cy} Q {cx} {cy-6} {cx+7} {cy} Q {cx} {cy+6} {cx-7} {cy} Z" fill="none" stroke="{stroke}" stroke-width="1.6"/>'
            f'<circle cx="{cx}" cy="{cy}" r="2.4" fill="{stroke}"/>'
        )
    if icon == "leaf":
        return (
            f'<path d="M {cx-5} {cy+5} Q {cx-6} {cy-5} {cx+6} {cy-6} Q {cx+5} {cy+6} {cx-5} {cy+5} Z" fill="none" stroke="{stroke}" stroke-width="1.6"/>'
            f'<line x1="{cx-5}" y1="{cy+5}" x2="{cx+2}" y2="{cy-2}" stroke="{stroke}" stroke-width="1.3"/>'
        )
    if icon == "flask":
        return (
            f'<path d="M {cx-2} {cy-6} L {cx-2} {cy-2} L {cx-7} {cy+6} L {cx+7} {cy+6} L {cx+2} {cy-2} L {cx+2} {cy-6} Z" fill="none" stroke="{stroke}" stroke-width="1.6" stroke-linejoin="round"/>'
            f'<line x1="{cx-4}" y1="{cy+3}" x2="{cx+4}" y2="{cy+3}" stroke="{stroke}" stroke-width="1.4"/>'
        )
    if icon == "bulb":
        return (
            f'<circle cx="{cx}" cy="{cy-2}" r="5" fill="none" stroke="{stroke}" stroke-width="1.6"/>'
            f'<line x1="{cx-2.5}" y1="{cy+5}" x2="{cx+2.5}" y2="{cy+5}" stroke="{stroke}" stroke-width="1.8" stroke-linecap="round"/>'
        )
    if icon == "ruler":
        return (
            f'<rect x="{cx-7}" y="{cy-3.5}" width="14" height="7" rx="1.5" fill="none" stroke="{stroke}" stroke-width="1.6"/>'
            f'<line x1="{cx-3}" y1="{cy-3.5}" x2="{cx-3}" y2="{cy}" stroke="{stroke}" stroke-width="1.3"/>'
            f'<line x1="{cx+1}" y1="{cy-3.5}" x2="{cx+1}" y2="{cy+1}" stroke="{stroke}" stroke-width="1.3"/>'
        )
    if icon == "pin":
        return (
            f'<path d="M {cx} {cy+7} C {cx-5} {cy+2}, {cx-6} {cy-5}, {cx} {cy-6} C {cx+6} {cy-5}, {cx+5} {cy+2}, {cx} {cy+7} Z" fill="none" stroke="{stroke}" stroke-width="1.6"/>'
            f'<circle cx="{cx}" cy="{cy-1.5}" r="2" fill="{stroke}"/>'
        )
    if icon == "link":
        return (
            f'<rect x="{cx-7}" y="{cy-2.8}" width="8" height="5.6" rx="2.8" fill="none" stroke="{stroke}" stroke-width="1.5"/>'
            f'<rect x="{cx-1}" y="{cy-2.8}" width="8" height="5.6" rx="2.8" fill="none" stroke="{stroke}" stroke-width="1.5"/>'
        )
    # check
    return f'<path d="M {cx-5} {cy} L {cx-1.5} {cy+4} L {cx+6} {cy-4.5}" fill="none" stroke="{stroke}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>'


def _strip_frame_svg(motif: str, primary: str, secondary: str) -> str:
    """Returns a 100% theme-tinted decorative SVG backdrop (viewBox 0 0 314 60) behind the 4 subject skill badges."""
    p_soft = _hex_tint(primary, 0.87)
    s_soft = _hex_tint(secondary, 0.82)
    p_mid = _hex_tint(primary, 0.55)
    if motif == "ruler":
        ticks = "".join(
            f'<line x1="{x}" y1="30" x2="{x}" y2="36" stroke="{primary}" stroke-width="1.2" opacity="0.75"/>'
            for x in range(22, 294, 14)
        ) + "".join(
            f'<line x1="{x}" y1="12" x2="{x}" y2="16" stroke="{secondary}" stroke-width="1.0" opacity="0.8"/>'
            for x in range(22, 294, 21)
        )
        return (
            f'<rect x="6" y="11" width="296" height="26" rx="6" fill="{p_soft}" stroke="{primary}" stroke-width="1.7"/>'
            f'<circle cx="15" cy="24" r="3" fill="#FFFFFF" stroke="{primary}" stroke-width="1.3"/>'
            f'<line x1="22" y1="18" x2="296" y2="18" stroke="{secondary}" stroke-width="1.1" opacity="0.35"/>'
            + ticks
        )
    if motif == "abacus":
        return (
            f'<rect x="6" y="10" width="296" height="28" rx="6" fill="{p_soft}" stroke="{primary}" stroke-width="1.8"/>'
            f'<rect x="6" y="10" width="14" height="28" rx="4" fill="{primary}"/>'
            f'<rect x="288" y="10" width="14" height="28" rx="4" fill="{primary}"/>'
            f'<line x1="20" y1="19" x2="288" y2="19" stroke="{p_mid}" stroke-width="1.7"/>'
            f'<line x1="20" y1="29" x2="288" y2="29" stroke="{p_mid}" stroke-width="1.7"/>'
            f'<circle cx="25" cy="19" r="3.4" fill="{secondary}"/>'
            f'<circle cx="25" cy="29" r="3.4" fill="{primary}"/>'
            f'<circle cx="283" cy="19" r="3.4" fill="{primary}"/>'
            f'<circle cx="283" cy="29" r="3.4" fill="{secondary}"/>'
        )
    if motif == "leaf_vine":
        return (
            f'<path d="M 10 24 C 48 14, 96 34, 152 24 C 208 14, 256 34, 294 24" fill="none" stroke="{primary}" stroke-width="2.6" stroke-linecap="round" opacity="0.7"/>'
            f'<rect x="16" y="15" width="270" height="18" rx="9" fill="{p_soft}" stroke="{primary}" stroke-width="1.5"/>'
            f'<path d="M 16 24 C 4 17, 4 10, 14 10 C 19 10, 21 18, 16 24 Z" fill="{secondary}" stroke="{primary}" stroke-width="1.1"/>'
            f'<path d="M 16 24 C 4 31, 4 38, 14 37 C 19 36, 21 29, 16 24 Z" fill="{primary}"/>'
            f'<path d="M 286 24 C 294 12, 307 13, 309 22 C 303 26, 293 26, 286 24 Z" fill="{primary}"/>'
            f'<path d="M 286 24 C 293 36, 305 36, 307 28 C 300 24, 292 24, 286 24 Z" fill="{secondary}" stroke="{primary}" stroke-width="1.1"/>'
        )
    if motif == "scroll_ribbon":
        return (
            f'<polygon points="274,12 310,12 299,24 310,36 274,36" fill="{s_soft}" stroke="{secondary}" stroke-width="1.5" stroke-linejoin="round"/>'
            f'<rect x="12" y="12" width="272" height="24" rx="2" fill="{p_soft}" stroke="{primary}" stroke-width="1.6"/>'
            f'<line x1="18" y1="16" x2="282" y2="16" stroke="{secondary}" stroke-width="1.1" opacity="0.65"/>'
            f'<line x1="18" y1="32" x2="282" y2="32" stroke="{secondary}" stroke-width="1.1" opacity="0.65"/>'
            f'<rect x="4" y="8" width="12" height="32" rx="6" fill="{secondary}" stroke="{primary}" stroke-width="1.4"/>'
        )
    if motif == "logic_blocks":
        return (
            f'<rect x="14" y="12" width="278" height="24" rx="7" fill="{p_soft}" stroke="{primary}" stroke-width="1.6"/>'
            f'<circle cx="9" cy="24" r="5" fill="{secondary}" stroke="{primary}" stroke-width="1.3"/>'
            f'<line x1="14" y1="24" x2="26" y2="24" stroke="{primary}" stroke-width="1.4"/>'
            f'<rect x="292" y="17" width="16" height="14" rx="4" fill="{primary}"/>'
            '<circle cx="300" cy="24" r="2.6" fill="#FFFFFF"/>'
            f'<line x1="22" y1="18" x2="286" y2="18" stroke="{primary}" stroke-width="1.1" stroke-dasharray="6,4" opacity="0.35"/>'
            f'<line x1="22" y1="30" x2="286" y2="30" stroke="{secondary}" stroke-width="1.1" stroke-dasharray="6,4" opacity="0.55"/>'
        )
    # Default: theme-tinted pencil
    return (
        f'<rect x="4" y="13" width="13" height="22" rx="4" fill="{secondary}" stroke="{primary}" stroke-width="1.4"/>'
        f'<rect x="14" y="13" width="6" height="22" fill="{p_mid}" stroke="{primary}" stroke-width="1.2"/>'
        f'<rect x="20" y="13" width="264" height="22" fill="{p_soft}" stroke="{primary}" stroke-width="1.6"/>'
        f'<line x1="20" y1="20" x2="284" y2="20" stroke="{s_soft}" stroke-width="2.2"/>'
        f'<polygon points="284,13 310,24 284,35" fill="{s_soft}" stroke="{primary}" stroke-width="1.5" stroke-linejoin="round"/>'
        f'<polygon points="301,20.2 310,24 301,27.8" fill="{primary}"/>'
    )


def render_habit_pencil_strip_svg(
    page_number: int,
    subject: str = "",
    primary: str = "#1B7F5C",
    secondary: str = "#F59E0B",
    strip_style: str = "auto",
    book_id: str = "",
) -> str:
    """Theme-synced 4-badge subject-skill header strip (fixed 74mm x 14mm footprint, zero H1-H7/hat jargon)."""
    motif = resolve_header_strip_style(subject=subject, style_override=strip_style, book_id=book_id)
    if motif == "none":
        return ""

    skills = _subject_skills(subject)
    active_idx = max(0, int(page_number or 1) - 1) % len(skills)
    frame_svg = _strip_frame_svg(motif, primary=primary, secondary=secondary)

    centers = (54, 118, 182, 246)
    badges: List[str] = []
    for i, (label, icon) in enumerate(skills):
        cx = centers[i]
        is_active = i == active_idx
        fill = primary if is_active else "#FFFFFF"
        ring = primary if is_active else (secondary if i == (active_idx + 1) % 4 else primary)
        icon_stroke = _contrast_ink(primary) if is_active else (secondary if i == (active_idx + 1) % 4 else primary)
        ring_w = "2.4" if is_active else "1.7"
        lbl_clr = primary if is_active else "#334155"
        lbl_wt = "800" if is_active else "600"
        badges.append(
            f'<circle cx="{cx}" cy="24" r="17.5" fill="{fill}" stroke="{ring}" stroke-width="{ring_w}"/>'
            + _skill_icon_svg(icon, cx, 24, icon_stroke)
            + f'<text x="{cx}" y="53" text-anchor="middle" font-size="8.2" font-weight="{lbl_wt}" fill="{lbl_clr}">{_esc(label)}</text>'
        )

    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 314 60" '
        f'style="width:74mm;height:14mm;flex-shrink:0;display:block;" aria-label="{_esc(subject or "subject")} {motif} strip">'
        + frame_svg
        + "".join(badges)
        + "</svg>"
    )


def render_abacus_svg(
    tens: int,
    ones: int,
    *,
    blank: bool = False,
    label: Optional[str] = None,
    show_box: bool = True,
) -> str:
    """Renders an exact T/O spike abacus (0..9 beads per spike) matching print-ready workbook clarity."""
    t = max(0, min(9, int(tens)))
    o = max(0, min(9, int(ones)))
    title_html = (
        f'<div style="font-size:10.5pt;font-weight:800;color:#1E1B4B;margin-bottom:0.6mm;text-align:center;">{_esc(label)}</div>'
        if label else ""
    )
    beads_svg = []
    if not blank:
        for i in range(t):
            cy = 77 - i * 7.2
            beads_svg.append(
                f'<ellipse cx="30" cy="{cy:.1f}" rx="10.5" ry="3.5" fill="#F87171" stroke="#B91C1C" stroke-width="1"/>'
                f'<ellipse cx="26.5" cy="{cy - 1.1:.1f}" rx="2.6" ry="1.0" fill="#FECACA" opacity="0.8"/>'
            )
        for i in range(o):
            cy = 77 - i * 7.2
            beads_svg.append(
                f'<ellipse cx="70" cy="{cy:.1f}" rx="10.5" ry="3.5" fill="#60A5FA" stroke="#1D4ED8" stroke-width="1"/>'
                f'<ellipse cx="66.5" cy="{cy - 1.1:.1f}" rx="2.6" ry="1.0" fill="#DBEAFE" opacity="0.8"/>'
            )
    box_html = (
        '<div style="width:13mm;height:7.5mm;border:1.8px solid #1E40AF;border-radius:6px;background:#FFFFFF;margin:1mm auto 0;"></div>'
        if show_box else ""
    )
    svg_sz = "width:20.5mm;height:20.5mm;" if blank else "width:17.5mm;height:18mm;"
    return (
        '<div style="display:inline-flex;flex-direction:column;align-items:center;padding:1mm 2mm;'
        'border:1.2px solid #E2E8F0;border-radius:9px;background:#FFFCF5;">'
        f'{title_html}'
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 98" style="{svg_sz}display:block;">'
        '<rect x="28.3" y="8" width="3.4" height="74" rx="1.7" fill="#92400E"/>'
        '<rect x="68.3" y="8" width="3.4" height="74" rx="1.7" fill="#92400E"/>'
        + "".join(beads_svg)
        + '<rect x="10" y="82" width="80" height="11" rx="3.5" fill="#92400E"/>'
        '<text x="30" y="90" text-anchor="middle" font-size="7" font-weight="800" fill="#FFFFFF">T</text>'
        '<text x="70" y="90" text-anchor="middle" font-size="7" font-weight="800" fill="#FFFFFF">O</text>'
        '</svg>'
        f'{box_html}</div>'
    )


def render_number_line_svg(
    start: int,
    end: int,
    mark: Optional[int] = None,
    marks: Optional[List[int]] = None,
) -> str:
    """Renders an exact horizontal number line with arrow tips, ticks, labels, optional single or multiple dots, and hop arcs."""
    s = int(start)
    e = int(end)
    if e <= s:
        e = s + 10
    steps = e - s
    if steps > 20:
        e = s + 20
        steps = 20
    x0, x1 = 36.0, 564.0
    dx = (x1 - x0) / steps
    mark_list: List[int] = []
    if marks:
        mark_list = sorted({int(v) for v in marks if s <= int(v) <= e})
    elif mark is not None and s <= int(mark) <= e:
        mark_list = [int(mark)]
    tick_font = "11" if steps >= 14 else "13"
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 62" style="width:100%;height:13.5mm;display:block;">',
        '<line x1="16" y1="30" x2="584" y2="30" stroke="#1E1B4B" stroke-width="2.2"/>',
        '<polygon points="10,30 20,25 20,35" fill="#1E1B4B"/>',
        '<polygon points="590,30 580,25 580,35" fill="#1E1B4B"/>',
    ]
    # Draw dashed hop arcs when 2+ marks are given (e.g. skip-count marks 2,4,6,8,10)
    if len(mark_list) >= 2:
        for i in range(len(mark_list) - 1):
            a_v, b_v = mark_list[i], mark_list[i + 1]
            ax = x0 + (a_v - s) * dx
            bx = x0 + (b_v - s) * dx
            mx = (ax + bx) / 2.0
            parts.append(
                f'<path d="M {ax:.1f} 27 Q {mx:.1f} 4 {bx:.1f} 27" fill="none" stroke="#EA580C" stroke-width="1.8" stroke-dasharray="4,3"/>'
                f'<text x="{mx:.1f}" y="12" text-anchor="middle" font-size="10" font-weight="800" fill="#B45309">+{b_v - a_v}</text>'
            )
    mark_set = set(mark_list)
    for i in range(steps + 1):
        x = x0 + i * dx
        val = s + i
        parts.append(f'<line x1="{x:.1f}" y1="23" x2="{x:.1f}" y2="37" stroke="#1E1B4B" stroke-width="1.8"/>')
        parts.append(f'<text x="{x:.1f}" y="54" text-anchor="middle" font-size="{tick_font}" font-weight="700" fill="#1E1B4B">{val}</text>')
        if val in mark_set:
            parts.append(f'<circle cx="{x:.1f}" cy="30" r="5.2" fill="#EA580C" stroke="#FFFFFF" stroke-width="1.5"/>')
    parts.append("</svg>")
    return "".join(parts)


def render_hundred_chart_html(start: int = 1, end: int = 100, blanks: Optional[set[int]] = None) -> str:
    """Renders a crisp 10-column number grid sized proportionally so 1-50 and 1-100 fit cleanly inside an A4 card."""
    s = max(1, int(start))
    e = min(100, max(s, int(end)))
    total = e - s + 1
    if total > 60:
        cell_h, font_pt = "5.8mm", "8.6pt"
    elif total > 40:
        cell_h, font_pt = "6.0mm", "9.2pt"
    else:
        cell_h, font_pt = "8.8mm", "10.5pt"
    blanks = blanks or set()
    cells = []
    for n in range(s, e + 1):
        if n in blanks:
            cells.append(
                f'<div style="border:1px solid #CBD5E1;height:{cell_h};display:flex;align-items:center;justify-content:center;background:#FFFFFF;">'
                '<span style="width:7mm;height:5.4mm;border:1.5px solid #2563EB;border-radius:4px;display:inline-block;"></span></div>'
            )
        else:
            cells.append(
                f'<div style="border:1px solid #CBD5E1;height:{cell_h};display:flex;align-items:center;justify-content:center;'
                f'font-size:{font_pt};font-weight:700;color:#1E1B4B;background:#FFFFFF;">{n}</div>'
            )
    return (
        '<div style="display:grid;grid-template-columns:repeat(10,1fr);border:1.5px solid #64748B;'
        'border-radius:8px;overflow:hidden;width:100%;margin:1.8mm 0;">'
        + "".join(cells)
        + "</div>"
    )


def render_beads_group_svg(tens: int, ones: int) -> str:
    """Renders exact bead necklaces of 10 + loose beads (with shine highlights and string rings)."""
    import math
    t = max(0, min(9, int(tens)))
    o = max(0, min(9, int(ones)))
    parts = ['<div style="display:inline-flex;flex-wrap:wrap;align-items:center;gap:2mm;margin:1mm 0;">']
    for _ in range(t):
        dots = ['<circle cx="16" cy="16" r="11" fill="none" stroke="#0369A1" stroke-width="0.9" opacity="0.55"/>']
        for k in range(10):
            ang = 2 * math.pi * k / 10
            cx = 16 + 11 * math.cos(ang)
            cy = 16 + 11 * math.sin(ang)
            dots.append(
                f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3.4" fill="#38BDF8" stroke="#0369A1" stroke-width="0.85"/>'
                f'<circle cx="{cx - 1.0:.1f}" cy="{cy - 1.0:.1f}" r="0.9" fill="#E0F2FE"/>'
            )
        parts.append(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" style="width:10.5mm;height:10.5mm;flex-shrink:0;">'
            + "".join(dots)
            + "</svg>"
        )
    if o > 0:
        cols = min(o, 5)
        rows = (o + cols - 1) // cols
        lw = cols * 11 + 4
        lh = rows * 11 + 4
        loose = []
        for i in range(o):
            cx = 7 + (i % cols) * 11
            cy = 7 + (i // cols) * 11
            loose.append(
                f'<circle cx="{cx}" cy="{cy}" r="3.6" fill="#38BDF8" stroke="#0369A1" stroke-width="0.85"/>'
                f'<circle cx="{cx - 1.1:.1f}" cy="{cy - 1.1:.1f}" r="1.0" fill="#E0F2FE"/>'
            )
        parts.append(
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {lw} {lh}" '
            f'style="width:{lw * 0.44:.1f}mm;height:{lh * 0.44:.1f}mm;flex-shrink:0;">'
            + "".join(loose)
            + "</svg>"
        )
    parts.append("</div>")
    return "".join(parts)


def render_loose_beads_svg(count: int, color: str = "#38BDF8") -> str:
    """Renders countable scattered loose beads in neat staggered rows (up to 30)."""
    n = max(1, min(30, int(count)))
    cols = min(8, max(5, (n + 2) // 3))
    rows = (n + cols - 1) // cols
    w = cols * 38 + 24
    h = rows * 30 + 18
    dots = []
    for i in range(n):
        r = i // cols
        c = i % cols
        cx = 22 + c * 38 + (10 if r % 2 == 1 else 0)
        cy = 18 + r * 28
        dots.append(
            f'<circle cx="{cx}" cy="{cy}" r="7.5" fill="{color}" stroke="#0369A1" stroke-width="1.3"/>'
            f'<circle cx="{cx - 2.2:.1f}" cy="{cy - 2.4:.1f}" r="2.0" fill="#E0F2FE"/>'
        )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
        f'style="width:100%;max-width:{min(145, w * 0.42):.1f}mm;height:auto;max-height:28mm;display:block;margin:1.5mm auto;">'
        + "".join(dots)
        + "</svg>"
    )


def render_number_cards_html(items: List[str], primary: str = "#1E3A8A", secondary: str = "#EA580C") -> str:
    """Renders cheerful awning-topped market stall number cards (supports '?' or '_' for blank cards)."""
    clean_items = [str(it).strip() for it in items if str(it).strip()][:6]
    if not clean_items:
        return ""
    cards = []
    for it in clean_items:
        is_blank = it in ("?", "_", "__", "___")
        body_txt = "" if is_blank else _esc(it)
        awning = "".join(
            f'<span style="flex:1;height:100%;background:{secondary if k % 2 == 0 else "#FFFFFF"};"></span>'
            for k in range(5)
        )
        cards.append(
            f'<div style="width:18mm;border:1.8px solid {primary};border-radius:6px;overflow:hidden;background:#FFFFFF;flex-shrink:0;">'
            f'<div style="display:flex;height:4.2mm;border-bottom:1.4px solid {primary};">{awning}</div>'
            f'<div style="height:10.5mm;display:flex;align-items:center;justify-content:center;'
            f'font-size:13pt;font-weight:800;color:#1E1B4B;">{body_txt}</div>'
            '</div>'
        )
    return (
        '<div style="display:flex;flex-wrap:wrap;justify-content:center;align-items:center;gap:4mm;margin:2mm 0;">'
        + "".join(cards)
        + "</div>"
    )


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
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} 86" style="width:100%;max-height:16mm;display:block;">'
        + "".join(parts[1:])
    )


def render_compare_box_html(left: str, right: str, primary: str = "#1D4ED8") -> str:
    """Renders a crisp comparison strip: [left] ( ) [right] for <, >, or =."""
    return (
        '<div style="display:inline-flex;align-items:center;gap:2.5mm;margin:0;'
        'padding:1.2mm 2.4mm;border-radius:10px;background:#F8FAFC;border:1px solid #E2E8F0;flex-shrink:0;">'
        f'<span style="min-width:10mm;text-align:center;padding:0.9mm 2mm;border-radius:7px;background:#FFFFFF;'
        f'border:1.8px solid {primary};font-size:12pt;font-weight:800;color:#1E1B4B;">{_esc(left)}</span>'
        '<span style="width:7.5mm;height:7.5mm;border-radius:50%;border:1.8px dashed #64748B;background:#FFFFFF;display:inline-block;"></span>'
        f'<span style="min-width:10mm;text-align:center;padding:0.9mm 2mm;border-radius:7px;background:#FFFFFF;'
        f'border:1.8px solid {primary};font-size:12pt;font-weight:800;color:#1E1B4B;">{_esc(right)}</span>'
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
        mk_list: Optional[List[int]] = None
        if len(parts) > 2 and parts[2]:
            vals = [int(x.strip()) for x in parts[2].split(",") if x.strip().lstrip("-").isdigit()]
            if vals:
                mk_list = vals
        return render_number_line_svg(s, e, marks=mk_list)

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

    def _loosebeads(m: re.Match) -> str:
        return render_loose_beads_svg(int(m.group(1).strip()))

    def _numcards(m: re.Match) -> str:
        items = [x.strip() for x in m.group(1).split("|")]
        return render_number_cards_html(items, primary=primary, secondary=secondary)

    def _character(m: re.Match) -> str:
        from app.services.assets.character_svgs import render_character_svg
        return render_character_svg(m.group(1).strip(), height_mm=24.0, uid=f"sc{abs(hash(m.group(0))) % 9999}")

    out = re.sub(r"\[\[abacus:([a-zA-Z0-9:]+)\]\]", lambda m: _try(m, _abacus), raw_html)
    out = re.sub(r"\[\[numberline:([0-9:,\-]+)\]\]", lambda m: _try(m, _numline), out)
    out = re.sub(r"\[\[hundredchart:([0-9:,]+)\]\]", lambda m: _try(m, _chart), out)
    out = re.sub(r"\[\[beads:([0-9:]+)\]\]", lambda m: _try(m, _beads), out)
    out = re.sub(r"\[\[loosebeads:([0-9]+)\]\]", lambda m: _try(m, _loosebeads), out)
    out = re.sub(r"\[\[numbercards:([^\]]+)\]\]", lambda m: _try(m, _numcards), out)
    out = re.sub(r"\[\[wordtrain:([^\]]+)\]\]", lambda m: _try(m, _train), out)
    out = re.sub(r"\[\[tenframe:([0-9]+)\]\]", lambda m: _try(m, _tenframe), out)
    out = re.sub(r"\[\[skipcount:([0-9:\-]+)\]\]", lambda m: _try(m, _skip), out)
    out = re.sub(r"\[\[compare:([^:\]]+:[^\]]+)\]\]", lambda m: _try(m, _cmp), out)
    out = re.sub(r"\[\[character:([a-zA-Z_]+)\]\]", lambda m: _try(m, _character), out)
    # Safety net: NEVER print any unexpanded/malformed [[widget:...]] tag literally to students
    out = re.sub(r"\[\[[a-zA-Z_]+:[^\]]*\]\]", "", out)
    return out


def _try(m: re.Match, fn) -> str:
    try:
        return fn(m)
    except Exception:
        return m.group(0)


def _strip_tags_plain(fragment: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", fragment or "")).strip()


def _replace_div_by_class(html_text: str, class_token: str, replacement: str) -> str:
    """Safely replaces the first <div ... class="...class_token...">...</div> matching its nested </div> depth."""
    m = re.search(rf'<div\b[^>]*class=["\'][^"\']*\b{re.escape(class_token)}\b[^"\']*["\'][^>]*>', html_text, flags=re.IGNORECASE)
    if not m:
        return html_text
    depth = 1
    for tok in re.finditer(r"<div\b[^>]*>|</div>", html_text[m.end():], flags=re.IGNORECASE):
        if tok.group(0).lower().startswith("<div"):
            depth += 1
        else:
            depth -= 1
            if depth == 0:
                end_pos = m.end() + tok.end()
                return html_text[:m.start()] + replacement + html_text[end_pos:]
    return html_text


def _split_top_level_divs(raw_html: str) -> List[Tuple[bool, str]]:
    """Splits HTML into ordered (is_div_card, chunk) segments by matching top-level <div>...</div> depth."""
    tokens = list(re.finditer(r"<div\b[^>]*>|</div>", raw_html, flags=re.IGNORECASE))
    if not tokens:
        return [(False, raw_html)]
    segments: List[Tuple[bool, str]] = []
    pos = 0
    depth = 0
    card_start = -1
    for tok in tokens:
        tag = tok.group(0).lower()
        if tag.startswith("<div"):
            if depth == 0:
                if tok.start() > pos:
                    segments.append((False, raw_html[pos:tok.start()]))
                card_start = tok.start()
            depth += 1
        else:
            if depth > 0:
                depth -= 1
                if depth == 0 and card_start >= 0:
                    segments.append((True, raw_html[card_start:tok.end()]))
                    pos = tok.end()
                    card_start = -1
    if pos < len(raw_html):
        segments.append((depth > 0, raw_html[pos:]))
    return segments


_TEACHER_CARD_TITLE_RE = re.compile(
    r"<h[234]\b[^>]*>.*?(?:teacher'?s?\s+notes?|note\s+for\s+teachers?|answer\s+key|solutions?\s+for\s+teacher).*?</h[234]>",
    flags=re.IGNORECASE | re.DOTALL,
)

_EMOJI_RUN_CHAR = r"[\U0001F300-\U0001FAFF\u2600-\u27BF]"


def _is_light_hex_bg(hex_color: str) -> bool:
    """True when a hex background is light/white enough for dark body text (luminance > 0.85)."""
    h = (hex_color or "").strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) == 8:
        # Respect translucent tint hexes like #4338CA12 (alpha <= 0x30)
        try:
            if int(h[6:8], 16) <= 48:
                return True
        except Exception:
            pass
        h = h[:6]
    if len(h) != 6:
        return True
    try:
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        return (0.299 * r + 0.587 * g + 0.114 * b) / 255.0 > 0.85
    except Exception:
        return True


def _force_white_card_open_tag(card_html: str) -> str:
    """Replaces saturated/dark inline background colors on a top-level card <div> with #FFFFFF (keeps border-left accent)."""
    m = re.match(r"^<div\b[^>]*>", card_html, flags=re.IGNORECASE)
    if not m:
        return card_html
    open_tag = m.group(0)

    def _fix_bg(bm: re.Match) -> str:
        val = bm.group(2)
        if _is_light_hex_bg(val):
            return bm.group(0)
        return f"{bm.group(1)}:#FFFFFF"

    fixed_tag = re.sub(
        r"(background(?:-color)?)\s*:\s*(#[0-9a-fA-F]{3,8})",
        _fix_bg,
        open_tag,
        flags=re.IGNORECASE,
    )
    return fixed_tag + card_html[m.end():]


_MATH_GRID_WORK_RE = re.compile(
    r"(?:[+\u2212\u00d7\u00f7]|"
    r"\b(?:add(?:ition)?|subtract(?:ion|ed)?|multiply|multiplication|"
    r"divide|division|sum|difference|product|quotient|calculate|compute|"
    r"column|regroup|carry|borrow|work\s+out|working|solve\s+each)\b)",
    flags=re.IGNORECASE,
)

_NON_GRID_MATH_PROMPT_RE = re.compile(
    r"\b(?:what happens|why|how many|how do|how did|how can|explain|describe|"
    r"one sentence|tell|write down|number name|names|which|who is who|"
    r"between|before|after|ascending|descending|in order|tens and ones|"
    r"find the mistake|spot the|correct answer|meaning|partner|share)\b",
    flags=re.IGNORECASE,
)


def sanitize_student_cards_html(raw_html: str, is_math: bool = False) -> str:
    """Universal post-LLM guard across ALL subjects: drops Teacher-Note cards, strips dark card fills, caps stacked emojis, and densifies big tile grids."""
    if not raw_html:
        return raw_html
    page_plain_low = _strip_tags_plain(raw_html).lower()
    is_math_bead_page = is_math and ("bracelet" in page_plain_low or "bead" in page_plain_low) and "prayer" not in page_plain_low
    segments = _split_top_level_divs(raw_html)
    out: List[str] = []
    for is_card, chunk in segments:
        if is_card and _TEACHER_CARD_TITLE_RE.search(chunk[:380]):
            continue
        if is_card:
            # Force crisp white background on top-level cards if LLM emitted solid dark accent fills (#E11D48, #0D9488, etc.)
            chunk = _force_white_card_open_tag(chunk)
            # Strip bogus 'True' label & guarantee checkboxes inside Self-Check / Check Yourself "I <verb>..." rows
            if re.search(r"<h[234]\b[^>]*>.*?(?:self[- ]?check|check\s+yourself|tick\s+what\s+you\s+can).*?</h[234]>", chunk[:380], flags=re.IGNORECASE | re.DOTALL):
                chunk = re.sub(
                    r'<span\s+class="wb-choice">\s*(<span\s+class="wb-chk">\s*</span>)\s*True\s*</span>(?=\s*I\s+[a-z]+\b)',
                    r"\1",
                    chunk,
                    flags=re.IGNORECASE,
                )
                chunk = re.sub(
                    r"<li\b([^>]*)>(\s*I\s+[a-z]+(?:\s+|$).*?)</li>",
                    lambda lm: lm.group(0) if "wb-chk" in lm.group(2) else f'<li{lm.group(1)}><span class="wb-chk"></span> {lm.group(2).lstrip()}</li>',
                    chunk,
                    flags=re.IGNORECASE | re.DOTALL,
                )
            # In Maths/Abacus, replace misplaced 🥚 / 📿 bead placeholders across the whole page before stacking
            if is_math_bead_page and "egg" not in _strip_tags_plain(chunk).lower() and "🥚" in chunk:
                bead_dot = (
                    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 18 18" style="width:4.4mm;height:4.4mm;vertical-align:middle;margin:1px;display:inline-block;">'
                    '<circle cx="9" cy="9" r="7" fill="#38BDF8" stroke="#0369A1" stroke-width="1.4"/>'
                    '<circle cx="6.6" cy="6.6" r="1.8" fill="#E0F2FE"/></svg>'
                )
                chunk = chunk.replace("🥚", bead_dot)
            if is_math_bead_page and "📿" in chunk:
                import math as _m
                dots = ['<circle cx="16" cy="16" r="11" fill="none" stroke="#0369A1" stroke-width="1" opacity="0.6"/>']
                for k in range(10):
                    ang = 2 * _m.pi * k / 10
                    cx = 16 + 11 * _m.cos(ang)
                    cy = 16 + 11 * _m.sin(ang)
                    dots.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3.2" fill="#38BDF8" stroke="#0369A1" stroke-width="0.8"/>')
                br_svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" style="width:7.5mm;height:7.5mm;vertical-align:middle;margin:1px;display:inline-block;">{"".join(dots)}</svg>'
                chunk = chunk.replace("📿", br_svg)

            # Wrap runs of 3+ emojis or bead SVGs inside a .wb-tile in a horizontal .wb-stack-row (never a flex-column skyscraper!)
            def _wrap_stack(tm: re.Match) -> str:
                inner = tm.group(1)
                count_icons = len(re.findall(_EMOJI_RUN_CHAR, inner)) + inner.count("<svg")
                if count_icons >= 3:
                    parts = re.split(r"<br\s*/?>", inner, maxsplit=1, flags=re.IGNORECASE)
                    if len(parts) == 2:
                        return f'<div class="wb-tile wb-tile-stack"><div class="wb-stack-row">{parts[0]}</div><div>{parts[1]}</div></div>'
                    return f'<div class="wb-tile wb-tile-stack"><div class="wb-stack-row">{inner}</div></div>'
                return tm.group(0)

            chunk = re.sub(r'<div\s+class="wb-tile"[^>]*>(.*?)</div>', _wrap_stack, chunk, flags=re.IGNORECASE | re.DOTALL)
            # Mark dense tile grids (6+ tiles) so they flow compactly in 5 columns without clipping
            if chunk.count('class="wb-tile') >= 6 and "wb-tile-dense" not in chunk:
                chunk = chunk.replace('class="wb-tile-grid"', 'class="wb-tile-grid wb-tile-dense"')
            # "Circle the correct answer" items should use hollow circles (wb-radio), not square checkboxes
            if "circle the correct" in chunk.lower():
                chunk = re.sub(
                    r"<li\b[^>]*>.*?circle\s+the\s+correct.*?</li>",
                    lambda lm: lm.group(0).replace('class="wb-chk"', 'class="wb-radio"'),
                    chunk,
                    flags=re.IGNORECASE | re.DOTALL,
                )

            # Put inline MCQ radio options (○ Opt1 ○ Opt2 ○ Opt3) onto their own clean horizontal flex row so text never breaks awkwardly mid-word
            def _wrap_inline_mcq(lm: re.Match) -> str:
                attrs = lm.group(1) or ""
                inner = lm.group(2)
                if "wb-opt-row" in inner or inner.count('class="wb-radio"') < 2:
                    return lm.group(0)
                first_pos = inner.find('<span class="wb-radio">')
                if first_pos <= 0:
                    return lm.group(0)
                stem = inner[:first_pos].strip()
                rest = inner[first_pos:].strip()
                # Split by <span class="wb-radio"></span> tokens
                raw_opts = [p.strip() for p in re.split(r'<span\s+class="wb-radio">\s*</span>', rest, flags=re.IGNORECASE) if p.strip()]
                if len(raw_opts) < 2:
                    return lm.group(0)
                opt_html = "".join(f'<span class="wb-choice"><span class="wb-radio"></span> {o}</span>' for o in raw_opts)
                return f'<li{attrs}>{stem}<div class="wb-opt-row">{opt_html}</div></li>'

            chunk = re.sub(r"<li\b([^>]*)>(.*?)</li>", _wrap_inline_mcq, chunk, flags=re.IGNORECASE | re.DOTALL)

            # Unwrap numbered/bulleted <li> that wraps ONLY a draw box (prevents "2. [Draw here]" inside <ol>)
            def _unwrap_draw_li(om: re.Match) -> str:
                open_t, inner, close_t = om.group(1), om.group(2), om.group(3)
                boxes: List[str] = []

                def _grab_li(lm: re.Match) -> str:
                    li_inner = lm.group(1)
                    bm = re.fullmatch(r'\s*(<div\s+class="wb-draw-box[^"]*"[^>]*>.*?</div>)\s*', li_inner, flags=re.IGNORECASE | re.DOTALL)
                    if bm:
                        boxes.append(bm.group(1))
                        return ""
                    return lm.group(0)

                cleaned_inner = re.sub(r"<li\b[^>]*>(.*?)</li>", _grab_li, inner, flags=re.IGNORECASE | re.DOTALL)
                if not boxes:
                    return om.group(0)
                return f"{open_t}{cleaned_inner}{close_t}{''.join(boxes)}"

            chunk = re.sub(r"(<(?:ol|ul)\b[^>]*>)(.*?)(</(?:ol|ul)>)", _unwrap_draw_li, chunk, flags=re.IGNORECASE | re.DOTALL)

            # If LLM dropped an orphan generic 'Draw here' box on a pure text Q&A card (no draw/sketch/colour/stick prompt), switch to Answer: lines
            m_dbox = re.search(r'<div\s+class="wb-draw-box"[^>]*>(.*?)</div>', chunk, flags=re.IGNORECASE | re.DOTALL)
            # If LLM dropped an orphan generic 'Draw' / 'Draw here' box beneath an already-rendered filled abacus widget on a read task, drop it
            if 'viewbox="0 0 100 98"' in chunk.lower() and m_dbox and re.fullmatch(r"\s*draw(?:\s+here)?\s*", _strip_tags_plain(m_dbox.group(1)), flags=re.IGNORECASE):
                no_box_low = _strip_tags_plain(chunk[:m_dbox.start()] + chunk[m_dbox.end():]).lower()
                if "write the number" in no_box_low and "draw" not in no_box_low:
                    chunk = chunk[:m_dbox.start()] + chunk[m_dbox.end():]
            elif m_dbox and re.fullmatch(r"\s*draw(?:\s+here)?\s*", _strip_tags_plain(m_dbox.group(1)), flags=re.IGNORECASE):
                chunk_no_box_plain = _strip_tags_plain(chunk[:m_dbox.start()] + chunk[m_dbox.end():]).lower()
                if (
                    "?" in chunk_no_box_plain
                    and not re.search(r"\b(?:draw|sketch|colour|color|paint|rangoli|stick|paste|diagram|circle|picture|abacus|number\s+line|look\s+at\s+each)\b", chunk_no_box_plain)
                ):
                    chunk = chunk[:m_dbox.start()] + '<div class="write-lines write-lines-plain"><span></span><span></span></div>' + chunk[m_dbox.end():]
                elif "number line" in chunk_no_box_plain and "just before" in chunk_no_box_plain and "draw" not in chunk_no_box_plain:
                    chunk = chunk[:m_dbox.start()] + '<div class="write-lines write-lines-plain"><span></span></div>' + chunk[m_dbox.end():]

            # In Maths/Abacus, default <div class="write-lines"> to plain ruled Answer: lines and reserve
            # the 7mm square calculation grid strictly for genuine arithmetic/column working prompts.
            if is_math and '<div class="write-lines">' in chunk:
                parts_wl = re.split(r'(<div\s+class="write-lines">)', chunk, flags=re.IGNORECASE)
                rebuilt: List[str] = [parts_wl[0]]
                for i_wl in range(1, len(parts_wl), 2):
                    tag_wl = parts_wl[i_wl]
                    after_wl = parts_wl[i_wl + 1] if i_wl + 1 < len(parts_wl) else ""
                    # Inspect the most recent prompt segment (fallback to nearby text before the box)
                    prev_plain = _strip_tags_plain(rebuilt[-1][-260:])
                    is_non_grid = bool(_NON_GRID_MATH_PROMPT_RE.search(prev_plain))
                    is_arith_work = bool(_MATH_GRID_WORK_RE.search(prev_plain))
                    if is_arith_work and not is_non_grid:
                        rebuilt.append(tag_wl)
                    else:
                        rebuilt.append('<div class="write-lines write-lines-plain">')
                    rebuilt.append(after_wl)
                chunk = "".join(rebuilt)

        # Auto-flow short 4-6 item lists (e.g. "___ ant", "___ cow") into a crisp 2-column grid for airy vertical rhythm
        def _maybe_2col_list(lm: re.Match) -> str:
            open_tag, body, close_tag = lm.group(1), lm.group(2), lm.group(3)
            if "grid-template-columns" in open_tag.lower() or "display:grid" in open_tag.lower():
                return lm.group(0)
            items = re.findall(r"<li\b[^>]*>.*?</li>", body, flags=re.IGNORECASE | re.DOTALL)
            if not (4 <= len(items) <= 6):
                return lm.group(0)
            if any(k in body.lower() for k in ("<div", "<table", "<svg", "wb-chk", "write-lines")):
                return lm.group(0)
            if all(len(_strip_tags_plain(it)) <= 26 for it in items):
                if 'style="' in open_tag.lower():
                    new_open = re.sub(
                        r'style="([^"]*)"',
                        r'style="\1;display:grid;grid-template-columns:1fr 1fr;column-gap:7mm;row-gap:2mm;padding-left:5.5mm;"',
                        open_tag,
                        count=1,
                        flags=re.IGNORECASE,
                    )
                else:
                    new_open = open_tag[:-1] + ' style="display:grid;grid-template-columns:1fr 1fr;column-gap:7mm;row-gap:2mm;padding-left:5.5mm;">'
                return f"{new_open}{body}{close_tag}"
            return lm.group(0)

        chunk = re.sub(r"(<(?:ol|ul)\b[^>]*>)(.*?)(</(?:ol|ul)>)", _maybe_2col_list, chunk, flags=re.IGNORECASE | re.DOTALL)

        out.append(chunk)
    return "".join(out)


def _is_student_task_card(card_html: str, p_low: str) -> bool:
    """True when a card asks the student to solve/answer/reflect — we must NEVER inject answer-leaking visuals."""
    hdr_m = re.search(r"<h[234]\b[^>]*>(.*?)</h[234]>", card_html, flags=re.IGNORECASE | re.DOTALL)
    hdr_low = _strip_tags_plain(hdr_m.group(1)).lower() if hdr_m else ""
    task_hdr_words = (
        "exercise", "short answer", "build and write", "fill in", "true or false",
        "spot the error", "spot the mistake", "find the error", "find the mistake",
        "tick what you can do", "how do you feel", "reflect", "check yourself",
        "self-check", "self-assessment", "quiz", "test", "challenge", "puzzle",
        "mental maths", "which pile", "which number", "what comes next",
    )
    if any(w in hdr_low for w in task_hdr_words):
        return True
    if card_html.count("wb-chk") >= 4 or "wb-blank" in card_html:
        if any(w in p_low for w in ("i can ", "build the number", "which number", "spot the", "find the mistake", "is this correct", "is this right")):
            return True
    return False


def _enrich_single_math_card(
    card_html: str,
    primary: str = "#1E3A8A",
    secondary: str = "#EA580C",
    suppress_skip_svg: bool = False,
) -> str:
    """Deterministically injects exact, relevant Maths/Abacus SVGs without EVER leaking answers or crossing sentences."""
    if not card_html or not card_html.lower().startswith("<div"):
        return card_html
    plain = _strip_tags_plain(card_html)
    p_low = plain.lower()
    has_svg = "<svg" in card_html.lower()
    has_chart = "grid-template-columns:repeat(10,1fr)" in card_html.lower()
    is_task = _is_student_task_card(card_html, p_low)
    is_checklist = (
        card_html.count("wb-chk") >= 4
        or bool(re.search(r"\b(tick what you can do|how do you feel|self[- ]check|check yourself|reflect)\b", p_low))
    )

    extra_html = ""
    out = card_html

    # 1. Compare boxes (e.g., 54 ☐ 8) — safe on task cards because the circle is blank!
    if "☐" in out and re.search(r"\d{1,3}\s*☐\s*\d{1,3}", out):
        out = re.sub(
            r"(\d{1,3})\s*☐\s*(\d{1,3})",
            lambda m: render_compare_box_html(m.group(1), m.group(2), primary=primary),
            out,
        )
        # Flow 3+ compare items in a crisp 2-column grid instead of a tall single column
        out = re.sub(
            r"<ol\b([^>]*)>((?:(?!<ol\b).)*?border:1\.8px solid.*?)</ol>",
            lambda om: om.group(0) if "wb-compare-grid" in (om.group(1) or "") or om.group(2).count("<li") < 3
            else f'<ol{om.group(1)} class="wb-compare-grid">{om.group(2)}</ol>',
            out,
            flags=re.IGNORECASE | re.DOTALL,
        )

    # Never inject auto-enrichment SVGs into reflection/self-check checklists!
    if is_checklist:
        return out

    hdr_m = re.search(r"<h[234]\b[^>]*>(.*?)</h[234]>", card_html, flags=re.IGNORECASE | re.DOTALL)
    hdr_low = _strip_tags_plain(hdr_m.group(1)).lower() if hdr_m else ""
    is_project_overview = bool(
        re.search(r"\b(project|what to do|make your|share your|mini[- ]?book|scrapbook|poster|materials)\b", hdr_low)
        or re.search(r"\bpages?\s+\d+\s+to\s+\d+\b", p_low)
    )
    is_draw_card = "wb-draw-box" in out.lower() or bool(re.search(r"\bdraw\b", p_low))

    # 2. Spike Abacus (filled example OR blank draw-your-own activity)
    if "abacus" in p_low and 'viewbox="0 0 100 98"' not in card_html.lower() and 'viewbox="0 0 100 100"' not in card_html.lower():
        is_draw_prompt = bool(re.search(r"\b(draw|sketch|try\s+making|try\s+to\s+show)\b", p_low))
        m_spikes = re.search(
            r"(\d)\s+(?:bracelets?|bundles?|beads?)\s+on\s+(?:the\s+)?(?:tens?|t)(?:\s+(?:spike|rod))?[^.?!]{0,40}?(\d)\s+(?:loose\s+)?(?:beads?)\s+on\s+(?:the\s+)?(?:ones?|o)(?:\s+(?:spike|rod))?",
            p_low,
        )
        m_to_list = re.findall(r"\bt\s+has\s+(\d)\s+beads?,\s*o\s+has\s+(\d)\s+beads?", p_low)
        # Non-greedy digit boundary so 'draw beads to show 45, 72 and 99' captures ALL numbers, not just '99'
        m_show_nums = re.search(
            r"\b(?:draw\s+beads\s+to\s+show|show|draw)\b[^.?!\d]{0,48}(\d{2}(?:\s*(?:,\s*(?:and\s+)?|\s+and\s+)\d{2})*)",
            p_low,
        )

        if is_draw_prompt and "wb-draw-box" in out.lower():
            if m_spikes:
                blank_svg = (
                    '<div style="display:flex;justify-content:center;align-items:center;gap:5mm;'
                    'padding:1mm 3mm;margin-top:0.9mm;border:1.5px dashed #94A3B8;border-radius:10px;background:#FFFFFF;">'
                    + render_abacus_svg(0, 0, blank=True, label=None, show_box=False)
                    + '<div style="display:flex;flex-direction:column;gap:1mm;font-size:10pt;font-weight:700;color:#1E1B4B;">'
                    '<span>Draw the beads on T and O</span>'
                    '<div style="display:flex;align-items:center;gap:2mm;">Number: <span class="wb-num-box" style="width:13mm;height:7.5mm;"></span></div>'
                    '</div></div>'
                )
                return re.sub(r'<div\s+class="wb-draw-box"[^>]*>.*?</div>', blank_svg, out, count=1, flags=re.IGNORECASE | re.DOTALL)
            if m_show_nums:
                nums = re.findall(r"\b\d{2}\b", m_show_nums.group(1))
                row = "".join(render_abacus_svg(0, 0, blank=True, label=n, show_box=False) for n in nums[:4])
                blank_svg = (
                    '<div style="display:flex;justify-content:center;flex-wrap:wrap;gap:4mm;'
                    'padding:1.2mm 3mm;margin-top:0.9mm;border:1.5px dashed #94A3B8;border-radius:10px;background:#FFFFFF;">'
                    + row + '</div>'
                )
                return re.sub(r'<div\s+class="wb-draw-box"[^>]*>.*?</div>', blank_svg, out, count=1, flags=re.IGNORECASE | re.DOTALL)
        elif m_to_list:
            # Read-the-abacus exercise: show the beads + blank box for the student to write the number!
            row = "".join(render_abacus_svg(int(t), int(o), show_box=True) for t, o in m_to_list[:3])
            extra_html += f'<div style="display:flex;justify-content:center;flex-wrap:wrap;gap:4mm;margin-top:1.5mm;">{row}</div>'
        elif m_spikes:
            t_n, o_n = int(m_spikes.group(1)), int(m_spikes.group(2))
            if is_task or is_draw_prompt:
                # NEVER leak the filled answer when asking the child to build/show the number
                extra_html += (
                    '<div style="display:flex;justify-content:center;align-items:center;gap:4mm;margin-top:0.9mm;'
                    'padding:0.9mm 3mm;background:#FFFFFF;border-radius:10px;border:1.4px dashed #94A3B8;">'
                    + render_abacus_svg(0, 0, blank=True, label=None, show_box=False)
                    + '<div style="font-size:10pt;font-weight:700;color:#475569;">Draw beads on T and O</div></div>'
                )
            else:
                num_val = t_n * 10 + o_n
                extra_html += (
                    '<div style="display:flex;justify-content:center;align-items:center;gap:4mm;margin-top:0.9mm;'
                    'padding:0.9mm 3mm;background:#F8FAFC;border-radius:10px;border:1px solid #E2E8F0;">'
                    + render_abacus_svg(t_n, o_n, show_box=False)
                    + f'<div style="font-size:11pt;font-weight:700;color:#1E1B4B;">'
                      f'<span style="color:#B91C1C;">{t_n}</span> Tens + '
                      f'<span style="color:#1D4ED8;">{o_n}</span> Ones = '
                      f'<span style="font-size:13.5pt;font-weight:800;color:{primary};">{num_val}</span></div>'
                    + '</div>'
                )

    # 3. Bead Bracelets & Loose Beads — ONLY on teaching cards (never leak "= 64" on draw/task cards, deduplicate repeated mentions!)
    if not extra_html and not has_svg and not is_task and not is_draw_card and not is_project_overview and ("bracelet" in p_low or "bundle" in p_low or "tens and" in p_low):
        bead_pairs = list(dict.fromkeys(
            (int(t), int(o))
            for t, o in re.findall(r"(\d)\s+(?:bracelets?|bundles?|groups?\s+of\s+ten|tens?)\s+and\s+(\d)\s+(?:loose\s+)?(?:beads?|ones?)", p_low)
        ))
        if len(bead_pairs) >= 2:
            # Show distinct piles side-by-side without leaking the total if the text asks a question
            hide_total = "?" in plain
            pile_cards = []
            for idx_p, (t_n, o_n) in enumerate(bead_pairs[:2], start=1):
                cap = f"Pile {idx_p}" if hide_total else f"{t_n}T + {o_n}O = {t_n * 10 + o_n}"
                pile_cards.append(
                    f'<div style="text-align:center;padding:1.5mm 2.5mm;background:#F0F9FF;border:1px solid #BAE6FD;border-radius:10px;">'
                    f'{render_beads_group_svg(t_n, o_n)}'
                    f'<div style="font-size:9.2pt;font-weight:800;color:#0369A1;">{cap}</div></div>'
                )
            extra_html += f'<div style="display:flex;flex-wrap:wrap;justify-content:space-around;gap:3mm;margin-top:1.5mm;">{"".join(pile_cards)}</div>'
        elif len(bead_pairs) == 1:
            t_n, o_n = bead_pairs[0]
            caption_txt = (
                "Count the bracelets and beads"
                if "?" in plain
                else f"{t_n} tens + {o_n} ones = {t_n * 10 + o_n}"
            )
            extra_html += (
                '<div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:3mm;'
                'margin-top:1.5mm;padding:1.5mm 3mm;background:#F0F9FF;border:1px solid #BAE6FD;border-radius:10px;">'
                + render_beads_group_svg(t_n, o_n)
                + f'<div style="font-size:10.5pt;font-weight:800;color:#0369A1;">{caption_txt}</div>'
                + '</div>'
            )

    # 4. Colourable Number Chart (1..50 or 51..100 or 1..100) — never inside Project instruction cards
    if not has_chart and not is_project_overview and re.search(r"\b(?:number\s+chart|hundred\s+chart|skip\s+count\s+charts?)\b", p_low):
        c_start, c_end = 1, 50
        if "51 to 100" in p_low or "51-100" in p_low:
            c_start, c_end = 51, 100
        elif "61 to 100" in p_low:
            c_start, c_end = 61, 100
        elif "1 to 100" in p_low or "hundred chart" in p_low:
            c_start, c_end = 1, 100
        if re.search(r"[0-9]\uFE0F?\u20E3|🔟", out) and "wb-tile-grid" in out.lower():
            swatches = [
                ("2s", "#FBCFE8", "#9D174D"),
                ("3s", "#BFDBFE", "#1E40AF"),
                ("4s", "#FEF08A", "#854D0E"),
                ("5s", "#BBF7D0", "#166534"),
                ("10s", "#FED7AA", "#9A3412"),
            ]
            legend = "".join(
                f'<span style="display:inline-flex;align-items:center;gap:1.5mm;padding:0.9mm 2.8mm;'
                f'border-radius:999px;background:{bg};border:1.3px solid {fg};color:{fg};font-size:9.2pt;font-weight:800;">'
                f'<span style="width:3.2mm;height:3.2mm;border-radius:50%;background:{fg};display:inline-block;"></span>{lbl}</span>'
                for lbl, bg, fg in swatches
            )
            legend_row = f'<div style="display:flex;flex-wrap:wrap;justify-content:center;gap:2.5mm;margin:1.5mm 0 2mm;">{legend}</div>'
            out = _replace_div_by_class(out, "wb-tile-grid", legend_row)
        extra_html += render_hundred_chart_html(c_start, c_end)

    # 5. Skip-counting hopping stones & Number lines — parse WITHIN A SINGLE SENTENCE ONLY, skip Project/multi-skip-chart cards & cards with existing number line!
    has_nl = 'viewbox="0 0 600 62"' in out.lower()
    if not extra_html and not has_svg and not has_chart and not has_nl and not is_task and not is_project_overview and not suppress_skip_svg and "write-lines" not in out.lower():
        sentences = [s.strip() for s in re.split(r"[.?!]+", p_low) if s.strip()]
        for sent in sentences:
            if "number chart" in sent or "hundred chart" in sent:
                continue
            m_seq = re.search(r"hop\s+forward\s+by\s+(\d+)\s*:\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)", sent)
            m_skip_by = re.search(r"(?:skip\s+count|jump\s+forward|frog\s+hops?).{0,26}\b(?:by|in)\s+(\d+)s?", sent)
            m_back_nl = re.search(r"hops?\s+backward\s+by\s+(\d+)\s+steps?\s+from\s+(\d+)", sent)
            m_fwd_nl = re.search(r"forward\s+from\s+(\d+)\s+to\s+(\d+)", sent)
            m_strips = re.search(r"number\s+(?:path\s+)?strips?.*?from\s+(\d+)\b", sent)

            if m_seq:
                step, start = int(m_seq.group(1)), int(m_seq.group(2))
                skip_svg = render_skip_count_svg(step, start, 5, primary=primary, secondary=secondary)
                if "wb-draw-box" in out.lower():
                    return re.sub(
                        r'<div\s+class="wb-draw-box"[^>]*>.*?</div>',
                        f'<div style="margin-top:1.5mm;padding:1.2mm 2mm;border-radius:10px;background:#F8FAFC;border:1px solid #E2E8F0;">{skip_svg}</div>',
                        out, count=1, flags=re.IGNORECASE | re.DOTALL,
                    )
                extra_html += skip_svg
                break
            if m_back_nl and "wb-draw-box" in out.lower():
                end_n = int(m_back_nl.group(2))
                start_n = max(0, end_n - 10)
                nl_html = (
                    '<div style="margin-top:1.5mm;padding:1.2mm 2.5mm;border-radius:10px;background:#F8FAFC;border:1px solid #E2E8F0;">'
                    + render_number_line_svg(start_n, end_n + 2, mark=end_n)
                    + '</div>'
                )
                return re.sub(r'<div\s+class="wb-draw-box"[^>]*>.*?</div>', nl_html, out, count=1, flags=re.IGNORECASE | re.DOTALL)
            if m_fwd_nl:
                a_n, b_n = int(m_fwd_nl.group(1)), int(m_fwd_nl.group(2))
                if 0 <= a_n < b_n <= 100 and (b_n - a_n) <= 16:
                    extra_html += (
                        '<div style="margin-top:1.5mm;padding:1.2mm 2.5mm;border-radius:10px;background:#F8FAFC;border:1px solid #E2E8F0;">'
                        + render_number_line_svg(max(0, a_n - 1), b_n + 1, mark=a_n)
                        + '</div>'
                    )
                    break
            if m_skip_by:
                step = int(m_skip_by.group(1))
                # ONLY read start from the SAME sentence!
                m_st = re.search(r"starts?\s+at\s+(\d+)", sent)
                m_colon = re.search(r":\s*(\d+)\s*,", sent)
                start = int(m_st.group(1)) if m_st else (int(m_colon.group(1)) if m_colon else 0)
                extra_html += (
                    '<div style="margin-top:1.5mm;padding:1.2mm 2mm;border-radius:10px;background:#F8FAFC;border:1px solid #E2E8F0;">'
                    + render_skip_count_svg(step, start, 6, primary=primary, secondary=secondary)
                    + '</div>'
                )
                break
            if m_strips and "wb-draw-box" in out.lower():
                st = int(m_strips.group(1))
                strip_html = (
                    '<div style="margin-top:1.5mm;padding:1.5mm 2.5mm;border-radius:10px;background:#F0FDF4;border:1.4px dashed #0D9488;">'
                    '<div style="font-size:8.5pt;font-weight:700;color:#0F766E;margin-bottom:0.8mm;">Sample Number Path Strip</div>'
                    + render_number_line_svg(st, st + 10, mark=st)
                    + '</div>'
                )
                return re.sub(r'<div\s+class="wb-draw-box"[^>]*>.*?</div>', strip_html, out, count=1, flags=re.IGNORECASE | re.DOTALL)

    # 6. Ascending / Descending Stall Number Cards — supports Oxford comma (", and 79"), replaces EACH standalone list in-place, places write-lines AFTER it!
    _num_sep = r"(?:\s*,\s*(?:and\s+)?|\s+and\s+)"
    _num_list_pat = rf"\d{{1,3}}(?:{_num_sep}\d{{1,3}}){{2,5}}"
    if not has_svg and ("ascending" in p_low or "descending" in p_low):
        # Mask answer-leaking sorted list inside "Try to put ... in ascending/descending order: 3, 7, 12, 38, 42, 65."
        # when an unsorted list of the same numbers already appears earlier in the card.
        def _mask_sorted_leak(lm: re.Match) -> str:
            cand_nums = [int(x) for x in re.findall(r"\d{1,3}", lm.group(2))]
            if len(cand_nums) >= 3 and (cand_nums == sorted(cand_nums) or cand_nums == sorted(cand_nums, reverse=True)):
                other_lists = re.findall(rf"\b({_num_list_pat})\b", out[: lm.start()], flags=re.IGNORECASE)
                for ol_str in other_lists:
                    ol_nums = [int(x) for x in re.findall(r"\d{1,3}", ol_str)]
                    if sorted(ol_nums) == sorted(cand_nums) and ol_nums != cand_nums:
                        return f"{lm.group(1)}."
            return lm.group(0)

        out = re.sub(
            rf"(try\s+to\s+put\b[^:<>\n]{{0,50}}\b(?:ascending|descending)\s+order)\s*:\s*({_num_list_pat})\.?",
            _mask_sorted_leak,
            out,
            flags=re.IGNORECASE,
        )
        # Re-read plain after masking so awning card builder picks the unsorted list
        plain = _strip_tags_plain(out)
        # Fix reversed order where LLM emitted <div class="write-lines"> BEFORE the numbers to sort
        out = re.sub(
            rf'(<div\s+class="write-lines[^"]*"[^>]*>.*?</div>)\s*(<p\b[^>]*>\s*{_num_list_pat}\s*</p>)',
            r"\2\1",
            out,
            flags=re.IGNORECASE | re.DOTALL,
        )

        def _replace_num_list_p(pm: re.Match) -> str:
            nums = [x.strip() for x in re.split(_num_sep, pm.group(1), flags=re.IGNORECASE) if x.strip().isdigit()]
            if 3 <= len(nums) <= 6:
                return render_number_cards_html(nums, primary=primary, secondary=secondary)
            return pm.group(0)

        new_out, n_rep = re.subn(
            rf"<p\b[^>]*>\s*({_num_list_pat})\s*</p>",
            _replace_num_list_p,
            out,
            flags=re.IGNORECASE,
        )
        if n_rep > 0:
            out = new_out
        elif not extra_html:
            m_list = re.search(rf"\b({_num_list_pat})\b", plain, flags=re.IGNORECASE)
            if m_list:
                nums = [x.strip() for x in re.split(_num_sep, m_list.group(1), flags=re.IGNORECASE) if x.strip().isdigit()]
                if 3 <= len(nums) <= 6:
                    cards_html = render_number_cards_html(nums, primary=primary, secondary=secondary)
                    # On Spot the Mistakes cards with "Think and tell", insert awning cards right before "Think and tell"
                    if "spot the mistake" in p_low and re.search(r"<p\b[^>]*>\s*(?:<strong\b[^>]*>|<b\b[^>]*>)?\s*think\s+and\s+tell", out, flags=re.IGNORECASE):
                        out = re.sub(
                            r"(<p\b[^>]*>\s*(?:<strong\b[^>]*>|<b\b[^>]*>)?\s*think\s+and\s+tell)",
                            cards_html + r"\1",
                            out,
                            count=1,
                            flags=re.IGNORECASE,
                        )
                    else:
                        extra_html += cards_html

    # 6b. Add crisp colour swatch pills inside any table with a "Colour" / "Color" header column
    if "<table" in out.lower() and re.search(r"<th\b[^>]*>\s*colou?rs?\s*</th>", out, flags=re.IGNORECASE):
        _swatch_map = {
            "pink": ("#FBCFE8", "#9D174D"),
            "blue": ("#BFDBFE", "#1E40AF"),
            "yellow": ("#FEF08A", "#854D0E"),
            "green": ("#BBF7D0", "#166534"),
            "orange": ("#FED7AA", "#9A3412"),
            "purple": ("#DDD6FE", "#5B21B6"),
            "red": ("#FECACA", "#991B1B"),
        }
        out = re.sub(
            r"(<td\b[^>]*>)\s*(Pink|Blue|Yellow|Green|Orange|Purple|Red)\s*(</td>)",
            lambda m: (
                f'{m.group(1)}<span style="display:inline-flex;align-items:center;gap:1.4mm;'
                f'padding:0.35mm 2mm;border-radius:999px;background:{_swatch_map[m.group(2).lower()][0]};'
                f'border:1px solid {_swatch_map[m.group(2).lower()][1]};color:{_swatch_map[m.group(2).lower()][1]};'
                f'font-weight:800;font-size:8.6pt;"><span style="width:2.4mm;height:2.4mm;border-radius:50%;'
                f'background:{_swatch_map[m.group(2).lower()][1]};display:inline-block;"></span>{m.group(2)}</span>{m.group(3)}'
            ),
            out,
            flags=re.IGNORECASE,
        )

    # 7. Reflow tall HTML tables (8+ data rows, e.g. 51-60) into two compact side-by-side tables
    if "<table" in out.lower():
        def _split_tall_table(tm: re.Match) -> str:
            t_inner = tm.group(1)
            rows = re.findall(r"<tr\b[^>]*>.*?</tr>", t_inner, flags=re.IGNORECASE | re.DOTALL)
            if len(rows) < 9:
                return tm.group(0)
            hdr = rows[0] if "<th" in rows[0].lower() else ""
            data_rows = rows[1:] if hdr else rows
            if len(data_rows) < 8:
                return tm.group(0)
            mid = (len(data_rows) + 1) // 2
            left_html = f'<table class="wb-mini-tbl">{hdr}{"".join(data_rows[:mid])}</table>'
            right_html = f'<table class="wb-mini-tbl">{hdr}{"".join(data_rows[mid:])}</table>'
            return f'<div style="display:grid;grid-template-columns:1fr 1fr;gap:3mm;margin-top:1mm;">{left_html}{right_html}</div>'

        out = re.sub(r"<table\b[^>]*>(.*?)</table>", _split_tall_table, out, flags=re.IGNORECASE | re.DOTALL)

    if extra_html:
        close_idx = out.rfind("</div>")
        if close_idx != -1:
            return out[:close_idx] + extra_html + out[close_idx:]
    return out


def enrich_math_cards_html(
    raw_html: str,
    primary: str = "#1E3A8A",
    secondary: str = "#EA580C",
    page_title: str = "",
) -> str:
    """Walks top-level card <div> blocks and enriches each Maths/Abacus card with deterministic vector visuals."""
    if not raw_html:
        return raw_html
    full_plain_raw = _strip_tags_plain(raw_html)
    raw_skip_steps = list(dict.fromkeys(
        re.findall(r"skip\s+count(?:ing)?\s+by\s+(\d+)s?", full_plain_raw, flags=re.IGNORECASE)
    ))
    suppress_skip_svg = (
        "grid-template-columns:repeat(10,1fr)" not in raw_html.lower()
        and (len(raw_skip_steps) >= 3 or (bool(raw_skip_steps) and "chart" in (page_title or "").lower()))
    )
    segments = _split_top_level_divs(raw_html)
    out: List[str] = []
    # Enrich all cards first, then deduplicate 1-50 / 1-100 charts (prefer keeping "Colour the chart" / Activity card)
    enriched_segments: List[tuple[bool, str]] = []
    for is_card, chunk in segments:
        if is_card:
            enriched_segments.append((
                True,
                _enrich_single_math_card(
                    chunk,
                    primary=primary,
                    secondary=secondary,
                    suppress_skip_svg=suppress_skip_svg,
                ),
            ))
        else:
            if 'viewbox="0 0 600 62"' in chunk.lower():
                chunk = re.sub(r'<svg\b[^>]*viewBox="0 0 600 62"[^>]*>.*?</svg>', "", chunk, flags=re.IGNORECASE | re.DOTALL)
            enriched_segments.append((False, chunk))

    chart_card_indices = [
        i for i, (is_c, ch) in enumerate(enriched_segments)
        if is_c and "grid-template-columns:repeat(10,1fr)" in ch.lower()
    ]
    if len(chart_card_indices) >= 2:
        keep_idx = next(
            (i for i in chart_card_indices if re.search(r"colou?r\s+the\s+chart|activity\s+\d+", _strip_tags_plain(enriched_segments[i][1]), flags=re.IGNORECASE)),
            chart_card_indices[0],
        )
        for ci in chart_card_indices:
            if ci != keep_idx:
                stripped = re.sub(
                    r'<div[^>]*style="[^"]*grid-template-columns:repeat\(10,1fr\)[^"]*"[^>]*>(?:<div[^>]*>.*?</div>\s*)+</div>',
                    "",
                    enriched_segments[ci][1],
                    flags=re.IGNORECASE | re.DOTALL,
                )
                enriched_segments[ci] = (True, stripped)
    enriched = "".join(ch for _, ch in enriched_segments)

    # Append a colourable number chart if page describes 3+ skip-counting patterns (or 'chart' title) and lacks a grid
    if "grid-template-columns:repeat(10,1fr)" not in enriched.lower():
        full_plain = _strip_tags_plain(enriched)
        steps_found: List[str] = []
        for s_val in re.findall(r"skip\s+count(?:ing)?\s+by\s+(\d+)s?", full_plain, flags=re.IGNORECASE):
            if s_val not in steps_found:
                steps_found.append(s_val)
        pt_low = (page_title or "").lower()
        if len(steps_found) >= 3 or (steps_found and "chart" in pt_low):
            all_nums = [int(n) for n in re.findall(r"\b\d{1,3}\b", full_plain) if 1 <= int(n) <= 100]
            c_end = 100 if (all_nums and max(all_nums) > 50) else 50
            c_start = 51 if ("51 to 100" in full_plain.lower() or "51-100" in full_plain.lower()) else 1
            palette = [
                ("#FBCFE8", "#9D174D"),
                ("#BFDBFE", "#1E40AF"),
                ("#FEF08A", "#854D0E"),
                ("#BBF7D0", "#166534"),
                ("#FED7AA", "#9A3412"),
                ("#DDD6FE", "#5B21B6"),
            ]
            swatches_html = "".join(
                f'<span style="display:inline-flex;align-items:center;gap:1.2mm;padding:0.5mm 2.2mm;'
                f'border-radius:999px;background:{palette[i % len(palette)][0]};border:1.2px solid {palette[i % len(palette)][1]};'
                f'color:{palette[i % len(palette)][1]};font-size:8.2pt;font-weight:800;">'
                f'<span style="width:2.5mm;height:2.5mm;border-radius:50%;background:{palette[i % len(palette)][1]};display:inline-block;"></span>{sv}s</span>'
                for i, sv in enumerate(steps_found[:6])
            )
            chart_card = (
                f'<div class="ai-card" style="background:#FFFFFF;border-radius:14px;padding:7px 12px;'
                f'box-shadow:0 3px 12px rgba(15,23,42,0.08);border-left:5.5px solid {primary};">'
                f'<div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:2mm;margin-bottom:1mm;">'
                f'<strong style="font-size:10pt;color:#1E1B4B;">Colour Chart ({c_start}\u2013{c_end})</strong>'
                f'<div style="display:flex;flex-wrap:wrap;gap:1.5mm;">{swatches_html}</div></div>'
                + render_hundred_chart_html(c_start, c_end)
                + "</div>"
            )
            enriched += chart_card
    return enriched


def build_math_story_visual_html(turns: List[dict], primary: str = "#1E3A8A", secondary: str = "#EA580C") -> str:
    """Builds a compact, dynamic visual math check strip below a Maths/Abacus story dialogue."""
    joined = " ".join(str(t.get("line", "")) for t in (turns or []))
    j_low = joined.lower()
    if not joined.strip():
        return ""

    # Compare two bead piles mentioned in dialogue (e.g. "54 beads ... 8 beads")
    bead_nums = [int(x) for x in re.findall(r"\b(\d{1,2})\s+beads?\b", j_low) if 1 <= int(x) <= 99]
    unique_beads: List[int] = []
    for n in bead_nums:
        if n not in unique_beads:
            unique_beads.append(n)
    if len(unique_beads) >= 2 and any(k in j_low for k in ("bigger", "more", "smaller", "fewer", "compare", "pile")):
        a, b = unique_beads[0], unique_beads[1]
        return (
            '<div style="background:#F8FAFC;border:1.5px solid #CBD5E1;border-radius:12px;padding:2.2mm 3.5mm;margin-top:1.5mm;">'
            f'<div style="font-size:8pt;font-weight:800;color:{primary};text-transform:uppercase;letter-spacing:0.05em;margin-bottom:1.2mm;text-align:center;">Count &amp; Compare Visual</div>'
            '<div style="display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:2.5mm;">'
            f'<div style="text-align:center;">{render_beads_group_svg(a // 10, a % 10)}'
            f'<div style="font-size:8.8pt;font-weight:700;color:#1E1B4B;">{a} ({a // 10}T {a % 10}O)</div></div>'
            + render_compare_box_html(str(a), str(b), primary=primary)
            + f'<div style="text-align:center;">{render_beads_group_svg(b // 10, b % 10)}'
            f'<div style="font-size:8.8pt;font-weight:700;color:#1E1B4B;">{b} ({b // 10}T {b % 10}O)</div></div>'
            '</div></div>'
        )

    # Single bracelet + loose bead demonstration in story (only when NOT a quiz/question asking "how many?")
    if "?" not in joined:
        m_br = re.search(r"(\d)\s+bracelets?\s+and\s+(\d)\s+(?:loose\s+)?beads?", j_low)
        if m_br:
            t_n, o_n = int(m_br.group(1)), int(m_br.group(2))
            return (
                '<div style="background:#F0F9FF;border:1.6px solid #BAE6FD;border-radius:14px;padding:2.8mm 4.5mm;margin-top:2.5mm;'
                'display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:3mm;">'
                + render_beads_group_svg(t_n, o_n)
                + f'<div style="font-size:11pt;font-weight:800;color:#0369A1;">{t_n} tens + {o_n} ones = {t_n * 10 + o_n}</div>'
                '</div>'
            )

    # Frog hopping stones in story (e.g. "2, 4, 6, 8, and 10")
    m_stones = re.search(r"stones?\s+(?:numbered\s+)?(\d+)\s*,\s*(\d+)\s*,\s*(\d+)(?:\s*,\s*(\d+))?", j_low)
    if m_stones:
        n1, n2 = int(m_stones.group(1)), int(m_stones.group(2))
        step = max(1, n2 - n1)
        return (
            '<div style="background:#F0FDF4;border:1.6px solid #BBF7D0;border-radius:14px;padding:2.5mm 4mm;margin-top:2.5mm;">'
            + render_skip_count_svg(step, n1, 5, primary=primary, secondary=secondary)
            + '</div>'
        )

    # Forward / backward counting on a number line
    if "forward" in j_low and "backward" in j_low and "number line" in j_low:
        return (
            '<div style="background:#F8FAFC;border:1.6px solid #CBD5E1;border-radius:14px;padding:2.5mm 4mm;margin-top:2.5mm;">'
            + render_number_line_svg(60, 70, 65)
            + '</div>'
        )
    return ""


def inject_character_svgs_html(raw_html: str) -> str:
    """Adds at most one tasteful full-body boy/girl SVG buddy to the first matching text card on a page."""
    if not raw_html or "wb-char-buddy" in raw_html or "wb-char-strip" in raw_html:
        return raw_html
    from app.services.assets.character_svgs import detect_characters_in_text, render_character_svg

    segments = _split_top_level_divs(raw_html)
    card_count = sum(1 for is_c, _ in segments if is_c)
    if card_count == 0 or card_count >= 5:
        return raw_html

    injected = False
    out: List[str] = []
    for idx, (is_card, chunk) in enumerate(segments):
        if is_card and not injected:
            low = chunk.lower()
            has_busy_visual = any(
                tok in low
                for tok in (
                    "<svg", "<img", "<table", "wb-draw-box",
                    "grid-template-columns:repeat(10,1fr)", "wb-tile-grid",
                    "wb-story-box", "write-lines", "wb-opt-row",
                )
            )
            if not has_busy_visual and chunk.count("wb-chk") < 4:
                plain = _strip_tags_plain(chunk)
                chars = detect_characters_in_text(plain, max_count=2)
                if chars:
                    m_open = re.match(r"^(<div\b[^>]*>)(.*)</div>$", chunk, flags=re.IGNORECASE | re.DOTALL)
                    if m_open:
                        svgs = "".join(
                            render_character_svg(k, height_mm=27.0 if len(chars) == 1 else 23.0, uid=f"cb{idx}_{i}")
                            for i, k in enumerate(chars)
                        )
                        if svgs:
                            wrapped = (
                                f"{m_open.group(1)}"
                                f'<div class="wb-char-row" style="display:flex;align-items:center;gap:3.5mm;width:100%;flex-wrap:nowrap;">'
                                f'<div style="flex:1 1 auto;min-width:0;">{m_open.group(2)}</div>'
                                f'<div class="wb-char-buddy" style="display:flex;align-items:flex-end;gap:1.5mm;flex-shrink:0;">{svgs}</div>'
                                f"</div></div>"
                            )
                            out.append(wrapped)
                            injected = True
                            continue
        out.append(chunk)
    return "".join(out)
