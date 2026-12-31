from __future__ import annotations

import hashlib
from pathlib import Path
from app.schemas.book import BookProject


def build_border_inner_svg(
    book: BookProject,
    width_mm: float = 210.0,
    height_mm: float = 297.0,
) -> tuple[str, float, float]:
    """
    Returns (inner_svg_elements, viewBox_w_px, viewBox_h_px) for a rich,
    ornamental vector border unique to this book project.
    """
    border_style = (getattr(book.config, "border_style", None) or "rounded_double").lower()
    if border_style in ("prism_corners", "gallery_spread", "corner_brackets"):
        border_style = "classic_double"
    if border_style == "none":
        return "", round(width_mm * 3.7795275591, 2), round(height_mm * 3.7795275591, 2)

    primary = book.config.primary_color or "#1B7F5C"
    secondary = book.config.secondary_color or "#F59E0B"

    mm_to_px = 3.7795275591
    w = round(width_mm * mm_to_px, 2)
    h = round(height_mm * mm_to_px, 2)
    m = round(8.5 * mm_to_px, 2)
    inner_m = round(11.5 * mm_to_px, 2)

    els = []

    if border_style == "botanical_corners":
        # Botanical Corner Flourish: delicate leaf/vine Bezier motifs in all 4 corners
        els.append(f'<rect x="{m}" y="{m}" width="{w - 2*m}" height="{h - 2*m}" rx="10" fill="none" stroke="{primary}" stroke-width="0.9" opacity="0.32"/>')
        els.append(f'<rect x="{inner_m}" y="{inner_m}" width="{w - 2*inner_m}" height="{h - 2*inner_m}" rx="7" fill="none" stroke="{secondary}" stroke-width="0.6" opacity="0.25"/>')
        # Reusable corner botanical group (top-left, then mirrored to other 3 corners)
        corner_svg = (
            f'<path d="M 0 38 C 0 14, 14 0, 38 0" fill="none" stroke="{primary}" stroke-width="1.6" stroke-linecap="round" opacity="0.65"/>'
            f'<path d="M 6 24 C 14 22, 20 14, 24 6" fill="none" stroke="{secondary}" stroke-width="1.1" stroke-linecap="round" opacity="0.7"/>'
            f'<path d="M 10 10 C 18 6, 24 12, 16 18 C 10 22, 6 16, 10 10 Z" fill="{secondary}" opacity="0.45"/>'
            f'<path d="M 26 4 C 32 2, 35 6, 30 10 C 26 12, 23 8, 26 4 Z" fill="{primary}" opacity="0.45"/>'
            f'<path d="M 4 26 C 2 32, 6 35, 10 30 C 12 26, 8 23, 4 26 Z" fill="{primary}" opacity="0.45"/>'
            f'<circle cx="6" cy="6" r="2.2" fill="{primary}" opacity="0.75"/>'
        )
        for tx, ty, sx, sy in [(m, m, 1, 1), (w - m, m, -1, 1), (m, h - m, 1, -1), (w - m, h - m, -1, -1)]:
            els.append(f'<g transform="translate({tx},{ty}) scale({sx},{sy})">{corner_svg}</g>')

    elif border_style == "modern_editorial":
        # Modern Editorial: stepped architectural corners + subtle gradient accent bars
        els.append(
            f'<defs><linearGradient id="edGrad" x1="0%" y1="0%" x2="100%" y2="0%">'
            f'<stop offset="0%" stop-color="{primary}" stop-opacity="0.1"/>'
            f'<stop offset="50%" stop-color="{secondary}" stop-opacity="0.65"/>'
            f'<stop offset="100%" stop-color="{primary}" stop-opacity="0.1"/>'
            f'</linearGradient></defs>'
        )
        els.append(f'<rect x="{m}" y="{m}" width="{w - 2*m}" height="{h - 2*m}" fill="none" stroke="{primary}" stroke-width="1.4" opacity="0.65"/>')
        els.append(f'<rect x="{m + 48}" y="{m - 1}" width="{w - 2*m - 96}" height="2.2" rx="1" fill="url(#edGrad)"/>')
        els.append(f'<rect x="{m + 48}" y="{h - m - 1.2}" width="{w - 2*m - 96}" height="2.2" rx="1" fill="url(#edGrad)"/>')
        step_svg = (
            f'<path d="M 0 28 L 0 8 L 8 8 L 8 0 L 28 0" fill="none" stroke="{primary}" stroke-width="1.8" stroke-linecap="square" opacity="0.65"/>'
            f'<rect x="3" y="3" width="4" height="4" fill="{secondary}" opacity="0.75"/>'
        )
        for tx, ty, sx, sy in [(m, m, 1, 1), (w - m, m, -1, 1), (m, h - m, 1, -1), (w - m, h - m, -1, -1)]:
            els.append(f'<g transform="translate({tx},{ty}) scale({sx},{sy})">{step_svg}</g>')

    elif border_style in ("storybook_ornate", "storybook_corner", "rounded_double"):
        # Storybook Ornate: scrolled corner medallions + soft inner dashed accent
        els.append(f'<rect x="{m}" y="{m}" width="{w - 2*m}" height="{h - 2*m}" rx="16" fill="none" stroke="{primary}" stroke-width="1.8" opacity="0.75"/>')
        els.append(f'<rect x="{inner_m}" y="{inner_m}" width="{w - 2*inner_m}" height="{h - 2*inner_m}" rx="12" fill="none" stroke="{secondary}" stroke-width="1.1" stroke-dasharray="4,5" opacity="0.75"/>')
        scroll_svg = (
            f'<path d="M 2 30 Q 2 2 30 2" fill="none" stroke="{primary}" stroke-width="1.8" stroke-linecap="round" opacity="0.6"/>'
            f'<path d="M 10 22 C 10 14, 14 10, 22 10" fill="none" stroke="{secondary}" stroke-width="1.2" stroke-linecap="round" opacity="0.75"/>'
            f'<circle cx="10" cy="10" r="3.2" fill="none" stroke="{primary}" stroke-width="1.1" opacity="0.65"/>'
            f'<circle cx="10" cy="10" r="1.4" fill="{secondary}" opacity="0.85"/>'
        )
        for tx, ty, sx, sy in [(m, m, 1, 1), (w - m, m, -1, 1), (m, h - m, 1, -1), (w - m, h - m, -1, -1)]:
            els.append(f'<g transform="translate({tx},{ty}) scale({sx},{sy})">{scroll_svg}</g>')

    elif border_style in ("art_deco", "academic_rules", "editorial_dots"):
        # Geometric Art Deco: layered diamond corner geometry + crisp double frame
        els.append(f'<rect x="{m}" y="{m}" width="{w - 2*m}" height="{h - 2*m}" fill="none" stroke="{primary}" stroke-width="1.0" opacity="0.35"/>')
        els.append(f'<rect x="{inner_m}" y="{inner_m}" width="{w - 2*inner_m}" height="{h - 2*inner_m}" fill="none" stroke="{primary}" stroke-width="0.6" opacity="0.22"/>')
        deco_svg = (
            f'<path d="M 0 32 L 0 0 L 32 0" fill="none" stroke="{primary}" stroke-width="1.8" opacity="0.65"/>'
            f'<polygon points="10,4 16,10 10,16 4,10" fill="none" stroke="{secondary}" stroke-width="1.2" opacity="0.8"/>'
            f'<polygon points="10,7 13,10 10,13 7,10" fill="{primary}" opacity="0.65"/>'
            f'<line x1="18" y1="6" x2="30" y2="6" stroke="{secondary}" stroke-width="1.0" opacity="0.6"/>'
            f'<line x1="6" y1="18" x2="6" y2="30" stroke="{secondary}" stroke-width="1.0" opacity="0.6"/>'
        )
        for tx, ty, sx, sy in [(m, m, 1, 1), (w - m, m, -1, 1), (m, h - m, 1, -1), (w - m, h - m, -1, -1)]:
            els.append(f'<g transform="translate({tx},{ty}) scale({sx},{sy})">{deco_svg}</g>')

    elif border_style == "top_bottom_rules":
        els.append(f'<line x1="{m}" y1="{m}" x2="{w - m}" y2="{m}" stroke="{primary}" stroke-width="2.0" opacity="0.7"/>')
        els.append(f'<line x1="{m}" y1="{m + 4}" x2="{w - m}" y2="{m + 4}" stroke="{secondary}" stroke-width="0.8" opacity="0.6"/>')
        els.append(f'<line x1="{m}" y1="{h - m}" x2="{w - m}" y2="{h - m}" stroke="{primary}" stroke-width="2.0" opacity="0.7"/>')
        els.append(f'<line x1="{m}" y1="{h - m - 4}" x2="{w - m}" y2="{h - m - 4}" stroke="{secondary}" stroke-width="0.8" opacity="0.6"/>')

    elif border_style == "classic_double":
        els.append(f'<rect x="{m}" y="{m}" width="{w - 2*m}" height="{h - 2*m}" fill="none" stroke="{primary}" stroke-width="1.4" opacity="0.45"/>')
        els.append(f'<rect x="{inner_m}" y="{inner_m}" width="{w - 2*inner_m}" height="{h - 2*inner_m}" fill="none" stroke="{primary}" stroke-width="0.7" opacity="0.35"/>')

    elif border_style == "swiss_editorial":
        els.append(f'<rect x="{m}" y="{m}" width="{w - 2*m}" height="{h - 2*m}" fill="none" stroke="{primary}" stroke-width="1.2" opacity="0.55"/>')
        els.append(f'<line x1="{m}" y1="{m}" x2="{m}" y2="{h - m}" stroke="{primary}" stroke-width="3.2" opacity="0.75"/>')
        els.append(f'<line x1="{m + 5}" y1="{m}" x2="{m + 5}" y2="{h - m}" stroke="{secondary}" stroke-width="1.0" opacity="0.65"/>')

    elif border_style == "soft_pill":
        els.append(f'<rect x="{m}" y="{m}" width="{w - 2*m}" height="{h - 2*m}" rx="28" fill="none" stroke="{primary}" stroke-width="1.4" opacity="0.45"/>')
        els.append(f'<rect x="{inner_m}" y="{inner_m}" width="{w - 2*inner_m}" height="{h - 2*inner_m}" rx="22" fill="none" stroke="{secondary}" stroke-width="0.8" opacity="0.35"/>')

    elif border_style == "dashed_notebook":
        els.append(f'<rect x="{m}" y="{m}" width="{w - 2*m}" height="{h - 2*m}" rx="12" fill="none" stroke="{primary}" stroke-width="1.3" stroke-dasharray="8,5" opacity="0.55"/>')

    elif border_style == "ribbon_spread":
        # Mirrored spread border: heavy diagonal outer tabs + subtle dashed binding guide
        els.append(f'<line x1="{m}" y1="{m}" x2="{w - m}" y2="{m}" stroke="{primary}" stroke-width="1.2" opacity="0.4"/>')
        els.append(f'<line x1="{m}" y1="{h - m}" x2="{w - m}" y2="{h - m}" stroke="{primary}" stroke-width="1.2" opacity="0.4"/>')
        els.append(f'<line x1="{w - m}" y1="{m}" x2="{w - m}" y2="{h - m}" stroke="{primary}" stroke-width="1.6" opacity="0.55"/>')
        els.append(f'<line x1="{m}" y1="{m}" x2="{m}" y2="{h - m}" stroke="{secondary}" stroke-width="1.1" stroke-dasharray="6,6" opacity="0.45"/>')
        # Extraordinary faceted outer corner ribbons (right side = outer edge on recto, mirrored via CSS for verso)
        els.append(f'<polygon points="{w - m - 52},{m - 2} {w - m + 2},{m - 2} {w - m + 2},{m + 52} {w - m - 14},{m + 36} {w - m - 14},{m + 14} {w - m - 36},{m + 14}" fill="{primary}" opacity="0.88"/>')
        els.append(f'<polygon points="{w - m - 38},{m + 4} {w - m - 4},{m + 4} {w - m - 4},{m + 38} {w - m - 12},{m + 30} {w - m - 12},{m + 12} {w - m - 30},{m + 12}" fill="{secondary}" opacity="0.85"/>')
        els.append(f'<polygon points="{w - m - 52},{h - m + 2} {w - m + 2},{h - m + 2} {w - m + 2},{h - m - 52} {w - m - 14},{h - m - 36} {w - m - 14},{h - m - 14} {w - m - 36},{h - m - 14}" fill="{primary}" opacity="0.88"/>')
        els.append(f'<polygon points="{w - m - 38},{h - m - 4} {w - m - 4},{h - m - 4} {w - m - 4},{h - m - 38} {w - m - 12},{h - m - 30} {w - m - 12},{h - m - 12} {w - m - 30},{h - m - 12}" fill="{secondary}" opacity="0.85"/>')
        # Inner spine anchor chevrons that meet at the center fold when 2 pages are open
        mid_y = h / 2.0
        els.append(f'<polygon points="{m - 3},{mid_y - 26} {m + 7},{mid_y} {m - 3},{mid_y + 26}" fill="{secondary}" opacity="0.7"/>')

    elif border_style == "notebook_margin":
        # Classic school notebook: soft binder punches + double vertical margin line (mirrored on even/odd spreads)
        els.append(f'<rect x="{m}" y="{m}" width="{w - 2*m}" height="{h - 2*m}" rx="6" fill="none" stroke="{primary}" stroke-width="0.9" opacity="0.32"/>')
        mx = m + 22
        els.append(f'<line x1="{mx}" y1="{m}" x2="{mx}" y2="{h - m}" stroke="{secondary}" stroke-width="1.4" opacity="0.72"/>')
        els.append(f'<line x1="{mx + 3.5}" y1="{m}" x2="{mx + 3.5}" y2="{h - m}" stroke="{secondary}" stroke-width="0.6" opacity="0.45"/>')
        for frac in (0.14, 0.32, 0.50, 0.68, 0.86):
            cy = round(h * frac, 1)
            els.append(f'<circle cx="{m + 9.5}" cy="{cy}" r="5.5" fill="#FFFFFF" stroke="{primary}" stroke-width="1.2" opacity="0.55"/>')

    elif border_style == "scallop_frame":
        # Playful pearl/scallop dotted frame around a crisp inner border (great for early grades)
        els.append(f'<rect x="{inner_m}" y="{inner_m}" width="{w - 2*inner_m}" height="{h - 2*inner_m}" rx="18" fill="none" stroke="{primary}" stroke-width="1.0" opacity="0.42"/>')
        els.append(
            f'<rect x="{m}" y="{m}" width="{w - 2*m}" height="{h - 2*m}" rx="20" '
            f'fill="none" stroke="{secondary}" stroke-width="6.0" stroke-linecap="round" stroke-dasharray="0.1,15" opacity="0.78"/>'
        )
        els.append(
            f'<rect x="{m}" y="{m}" width="{w - 2*m}" height="{h - 2*m}" rx="20" '
            f'fill="none" stroke="{primary}" stroke-width="1.1" opacity="0.35"/>'
        )

    elif border_style == "ticket_notch":
        # Boutique concave notched-corner frame with double hairline and corner dots
        def _notch_path(ox: float, oy: float, r: float) -> str:
            x1, x2 = ox, w - ox
            y1, y2 = oy, h - oy
            return (
                f"M {x1 + r} {y1} L {x2 - r} {y1} "
                f"A {r} {r} 0 0 0 {x2} {y1 + r} L {x2} {y2 - r} "
                f"A {r} {r} 0 0 0 {x2 - r} {y2} L {x1 + r} {y2} "
                f"A {r} {r} 0 0 0 {x1} {y2 - r} L {x1} {y1 + r} "
                f"A {r} {r} 0 0 0 {x1 + r} {y1} Z"
            )
        els.append(f'<path d="{_notch_path(m, m, 18)}" fill="none" stroke="{primary}" stroke-width="1.8" opacity="0.7"/>')
        els.append(f'<path d="{_notch_path(inner_m, inner_m, 14)}" fill="none" stroke="{secondary}" stroke-width="0.9" opacity="0.65"/>')
        for cx, cy in [(m + 3, m + 3), (w - m - 3, m + 3), (m + 3, h - m - 3), (w - m - 3, h - m - 3)]:
            els.append(f'<circle cx="{cx}" cy="{cy}" r="2.2" fill="{secondary}" opacity="0.85"/>')

    elif border_style == "dot_frame":
        # Airy dotted border with small diamond corner accents
        els.append(
            f'<rect x="{m}" y="{m}" width="{w - 2*m}" height="{h - 2*m}" rx="8" '
            f'fill="none" stroke="{primary}" stroke-width="2.2" stroke-linecap="round" stroke-dasharray="1.5,10" opacity="0.62"/>'
        )
        for cx, cy in [(m, m), (w - m, m), (m, h - m), (w - m, h - m)]:
            els.append(f'<polygon points="{cx},{cy - 5} {cx + 5},{cy} {cx},{cy + 5} {cx - 5},{cy}" fill="{secondary}" opacity="0.9"/>')

    elif border_style == "header_footer_band":
        # Clean modern textbook top/bottom full-width accent bands with open sides
        els.append(f'<rect x="0" y="0" width="{w}" height="12" fill="{primary}" opacity="0.9"/>')
        els.append(f'<rect x="0" y="12" width="{w}" height="3.5" fill="{secondary}" opacity="0.85"/>')
        els.append(f'<rect x="0" y="{h - 14}" width="{w}" height="14" fill="{primary}" opacity="0.9"/>')
        els.append(f'<rect x="0" y="{h - 17.5}" width="{w}" height="3.5" fill="{secondary}" opacity="0.85"/>')

    elif border_style == "gradient_edge":
        els.append(
            f'<defs><linearGradient id="edgeGrad" x1="0%" y1="0%" x2="100%" y2="100%">'
            f'<stop offset="0%" stop-color="{primary}" stop-opacity="0.65"/>'
            f'<stop offset="100%" stop-color="{secondary}" stop-opacity="0.65"/>'
            f'</linearGradient></defs>'
        )
        els.append(f'<rect x="{m}" y="{m}" width="{w - 2*m}" height="{h - 2*m}" rx="14" fill="none" stroke="url(#edgeGrad)" stroke-width="2.0"/>')

    else:
        # simple_thin: Clean minimalist single-line publication frame
        els.append(f'<rect x="{m}" y="{m}" width="{w - 2*m}" height="{h - 2*m}" rx="8" fill="none" stroke="{primary}" stroke-width="0.9" opacity="0.3"/>')

    return "\n".join(els), w, h


def get_border_safe_padding_mm(
    border_style: str | None,
    *,
    logo_position: str | None = None,
    logo_enabled: bool = False,
) -> dict[str, float]:
    """
    Returns safe inner padding (top, right, bottom, left in mm) so text, headers,
    footers, academy logo, and illustrations never overlap or hide behind the selected border.
    All vector borders sit inside 8.5mm..11.5mm; corner/spine borders need extra margin.
    """
    bs = (border_style or "rounded_double").lower().strip()
    if bs in ("prism_corners", "gallery_spread", "corner_brackets"):
        bs = "classic_double"
    if bs == "none":
        pad = {"top": 14.0, "right": 14.0, "bottom": 14.0, "left": 14.0}
    elif bs in ("simple_thin", "dashed_notebook", "gradient_edge", "top_bottom_rules", "dot_frame"):
        pad = {"top": 16.0, "right": 15.0, "bottom": 15.0, "left": 15.0}
    elif bs == "header_footer_band":
        pad = {"top": 17.0, "right": 14.0, "bottom": 16.0, "left": 14.0}
    elif bs == "notebook_margin":
        pad = {"top": 16.0, "right": 15.0, "bottom": 15.0, "left": 19.0}
    elif bs in ("scallop_frame", "ticket_notch"):
        pad = {"top": 17.0, "right": 16.0, "bottom": 16.0, "left": 16.0}
    elif bs == "swiss_editorial":
        # Thick 3.2px left spine + 5px secondary line at x=8.5mm..10.5mm
        pad = {"top": 16.0, "right": 15.0, "bottom": 15.0, "left": 18.0}
    else:
        # Ornate / corner / double borders extend up to ~15-16mm at corners
        pad = {"top": 18.0, "right": 17.0, "bottom": 16.0, "left": 17.0}

    if logo_enabled and logo_position:
        pos = str(logo_position).lower()
        if pos.startswith("top_"):
            pad["top"] = max(pad["top"], 24.0)
        elif pos.startswith("bottom_"):
            pad["bottom"] = max(pad["bottom"], 23.5)
        # When pos == "footer", the logo sits cleanly inline inside the footer row (no extra dead margin).
    return pad


def available_content_size_mm(book: BookProject) -> tuple[float, float]:
    """
    Computes usable (width_mm, height_mm) inside the selected custom border and logo safe zone,
    excluding header (~16mm) and footer (~11mm) zones.
    """
    from app.services.design.themes import resolve_logo_position

    dims = book.config.dimensions
    w = float(dims.width_mm or 210.0)
    h = float(dims.height_mm or 297.0)
    if dims.orientation == "landscape" and w < h:
        w, h = h, w
    logo_cfg = getattr(book.config, "logo", None)
    logo_enabled = bool(getattr(logo_cfg, "enabled", False) and getattr(logo_cfg, "show_on_interior", True)) if logo_cfg else False
    logo_pos = resolve_logo_position(book) if logo_enabled else None
    pad = get_border_safe_padding_mm(
        getattr(book.config, "border_style", None),
        logo_position=logo_pos,
        logo_enabled=logo_enabled,
    )
    usable_w = max(80.0, w - pad["left"] - pad["right"])
    usable_h = max(120.0, h - pad["top"] - pad["bottom"] - 27.0)
    return round(usable_w, 2), round(usable_h, 2)


def generate_unique_book_border_svg(
    book: BookProject,
    width_mm: float = 210.0,
    height_mm: float = 297.0,
) -> str:
    inner, w, h = build_border_inner_svg(book, width_mm=width_mm, height_mm=height_mm)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width_mm}mm" height="{height_mm}mm" viewBox="0 0 {w} {h}">\n'
        f'{inner}\n'
        '</svg>'
    )


def ensure_book_border_file(project_dir: Path, book: BookProject) -> Path:
    border_dir = project_dir / "assets" / "borders"
    border_dir.mkdir(parents=True, exist_ok=True)
    border_path = border_dir / "book_border.svg"
    svg_str = generate_unique_book_border_svg(
        book,
        width_mm=book.config.dimensions.width_mm,
        height_mm=book.config.dimensions.height_mm,
    )
    border_path.write_text(svg_str, encoding="utf-8")
    return border_path
