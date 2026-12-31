from typing import Any, Dict, List

THEMES: Dict[str, Dict[str, Any]] = {
    "nature_workbook": {
        "theme_id": "nature_workbook",
        "name": "Nature & Environment Workbook",
        "primary_color": "#1B7F5C",
        "secondary_color": "#F59E0B",
        "accent_color": "#0284C7",
        "background_color": "#FFFFFF",
        "surface_color": "#F0FDF4",
        "surface_alt": "#FEFCE8",
        "text_color": "#1E293B",
        "muted_text": "#475569",
        "border_style": "rounded_double",
        "heading_font": "Fredoka",
        "body_font": "Andika",
    },
    "science_lab": {
        "theme_id": "science_lab",
        "name": "Science Discovery",
        "primary_color": "#1D4ED8",
        "secondary_color": "#0EA5E9",
        "accent_color": "#10B981",
        "background_color": "#FFFFFF",
        "surface_color": "#EFF6FF",
        "surface_alt": "#ECFEFF",
        "text_color": "#0F172A",
        "muted_text": "#475569",
        "border_style": "simple_thin",
        "heading_font": "Fredoka",
        "body_font": "Andika",
    },
    "bright_kids": {
        "theme_id": "bright_kids",
        "name": "Bright Children's Workbook",
        "primary_color": "#EA580C",
        "secondary_color": "#FACC15",
        "accent_color": "#7C3AED",
        "background_color": "#FFFFFF",
        "surface_color": "#FFF7ED",
        "surface_alt": "#FEFCE8",
        "text_color": "#1E293B",
        "muted_text": "#64748B",
        "border_style": "storybook_corner",
        "heading_font": "Fredoka",
        "body_font": "Andika",
    },
    "minimal_edu": {
        "theme_id": "minimal_edu",
        "name": "Minimal Educational",
        "primary_color": "#0F172A",
        "secondary_color": "#3B82F6",
        "accent_color": "#64748B",
        "background_color": "#FFFFFF",
        "surface_color": "#F8FAFC",
        "surface_alt": "#F1F5F9",
        "text_color": "#0F172A",
        "muted_text": "#475569",
        "border_style": "simple_thin",
        "heading_font": "Georgia",
        "body_font": "Segoe UI",
    },
    "ocean_explorer": {
        "theme_id": "ocean_explorer",
        "name": "Ocean Explorer",
        "primary_color": "#0F766E",
        "secondary_color": "#F97316",
        "accent_color": "#0EA5E9",
        "background_color": "#FFFFFF",
        "surface_color": "#F0FDFA",
        "surface_alt": "#FFF7ED",
        "text_color": "#0F172A",
        "muted_text": "#475569",
        "border_style": "rounded_double",
        "heading_font": "Fredoka",
        "body_font": "Andika",
    },
    "royal_storybook": {
        "theme_id": "royal_storybook",
        "name": "Royal Storybook",
        "primary_color": "#4338CA",
        "secondary_color": "#F59E0B",
        "accent_color": "#EC4899",
        "background_color": "#FFFFFF",
        "surface_color": "#EEF2FF",
        "surface_alt": "#FDF2F8",
        "text_color": "#1E1B4B",
        "muted_text": "#475569",
        "border_style": "storybook_corner",
        "heading_font": "Georgia",
        "body_font": "Segoe UI",
    },
    "sunset_creative": {
        "theme_id": "sunset_creative",
        "name": "Sunset Creative Studio",
        "primary_color": "#BE123C",
        "secondary_color": "#FB923C",
        "accent_color": "#7E22CE",
        "background_color": "#FFFFFF",
        "surface_color": "#FFF1F2",
        "surface_alt": "#FFF7ED",
        "text_color": "#1E293B",
        "muted_text": "#475569",
        "border_style": "rounded_double",
        "heading_font": "Fredoka",
        "body_font": "Andika",
    },
    "pastel_play": {
        "theme_id": "pastel_play",
        "name": "Pastel Playbook",
        "primary_color": "#7C3AED",
        "secondary_color": "#10B981",
        "accent_color": "#F43F5E",
        "background_color": "#FFFFFF",
        "surface_color": "#FAF5FF",
        "surface_alt": "#ECFDF5",
        "text_color": "#1E293B",
        "muted_text": "#64748B",
        "border_style": "storybook_corner",
        "heading_font": "Fredoka",
        "body_font": "Andika",
    },
}

FONTS_LIBRARY: List[Dict[str, str]] = [
    {
        "family": "Poppins",
        "category": "Primary Brand / Geometric Sans",
        "license": "SIL Open Font License 1.1",
        "print_safe": "Yes (install Poppins TTF/OTF for local print)",
        "sample": "MI WAY — Multiple Intelligence Way",
    },
    {
        "family": "Fredoka",
        "category": "Friendly Rounded Display / Headings",
        "license": "SIL Open Font License 1.1",
        "print_safe": "Yes (Google Fonts)",
        "sample": "Playful & bold chapter titles for kids!",
    },
    {
        "family": "Quicksand",
        "category": "Clean Rounded Sans / Body",
        "license": "SIL Open Font License 1.1",
        "print_safe": "Yes (Google Fonts)",
        "sample": "Soft, super-readable text for young learners.",
    },
    {
        "family": "Plus Jakarta Sans",
        "category": "Modern Geometric Sans / Workbooks",
        "license": "SIL Open Font License 1.1",
        "print_safe": "Yes (Google Fonts)",
        "sample": "Crisp layout for Math, Science & Abacus.",
    },
    {
        "family": "Merriweather",
        "category": "Classic Editorial Serif / Stories",
        "license": "SIL Open Font License 1.1",
        "print_safe": "Yes (Google Fonts)",
        "sample": "Warm, legible reading for storybooks and textbooks.",
    },
    {
        "family": "Nunito",
        "category": "Primary Rounded Sans (Workbook Default)",
        "license": "SIL Open Font License 1.1",
        "print_safe": "Yes (Google Fonts)",
        "sample": "Fun & friendly reading for young learners!",
    },
    {
        "family": "Trebuchet MS",
        "category": "Display / Headings",
        "license": "System / Standard PostScript-compatible",
        "print_safe": "Yes",
        "sample": "Environmental Science for Kids",
    },
    {
        "family": "Georgia",
        "category": "Editorial Serif",
        "license": "System Standard",
        "print_safe": "Yes",
        "sample": "Storybook and chapter narrative.",
    },
]

BORDER_STYLES: List[Dict[str, str]] = [
    {"id": "classic_double", "name": "Classic Double Frame", "description": "Traditional two-line publication border"},
    {"id": "modern_editorial", "name": "Modern Editorial", "description": "Stepped architectural corners with subtle gradient accent bars"},
    {"id": "storybook_ornate", "name": "Storybook Ornate", "description": "Scrolled corner medallions with a soft inner dashed accent"},
    {"id": "soft_pill", "name": "Soft Pill Frame", "description": "Generously rounded modern workbook frame"},
    {"id": "dashed_notebook", "name": "Dashed Notebook", "description": "Playful stitched-look dashed border"},
    {"id": "notebook_margin", "name": "Notebook Margin", "description": "Spiral punch holes with classic double margin line"},
    {"id": "scallop_frame", "name": "Playful Scallop", "description": "Soft dotted pearl frame for early-grade workbooks"},
    {"id": "ticket_notch", "name": "Ticket Notch", "description": "Concave notched corners with crisp double hairline"},
    {"id": "dot_frame", "name": "Dot Frame", "description": "Airy evenly spaced dots with corner diamonds"},
    {"id": "header_footer_band", "name": "Accent Band", "description": "Modern textbook top & bottom color bars with open sides"},
    {"id": "top_bottom_rules", "name": "Top & Bottom Rules", "description": "Clean horizontal accent bars at top and bottom"},
    {"id": "swiss_editorial", "name": "Swiss Editorial", "description": "Bold left accent spine with minimalist outer rule"},
    {"id": "ribbon_spread", "name": "Ribbon Spread", "description": "Mirrored outer diagonal tabs linking facing open pages"},
    {"id": "gradient_edge", "name": "Gradient Edge", "description": "Soft primary-to-secondary gradient frame"},
    {"id": "simple_thin", "name": "Clean Minimalist", "description": "Ultra-clean single hairline publication frame"},
    {"id": "none", "name": "Borderless", "description": "Clean edge-to-edge layout without page border"},
]


def get_theme(theme_id: str, primary_override: str = "", secondary_override: str = "") -> Dict[str, Any]:
    base = dict(THEMES.get(theme_id, THEMES["nature_workbook"]))
    if primary_override:
        base["primary_color"] = primary_override
    if secondary_override:
        base["secondary_color"] = secondary_override
    return base


# Unified Design Tokens (Phase 1)
SPACING_SCALE_MM: Dict[str, float] = {
    "xs": 2.0,
    "sm": 4.0,
    "md": 8.0,
    "lg": 12.0,
    "xl": 16.0,
    "2xl": 24.0,
}

TYPE_SCALE_PT: Dict[str, float] = {
    "cover_title": 28.0,
    "h1": 18.0,
    "h2": 13.5,
    "body": 11.5,
    "callout": 10.5,
    "caption": 9.0,
}

LINE_HEIGHTS: Dict[str, float] = {
    "tight": 1.25,
    "normal": 1.55,
    "relaxed": 1.7,
}


GRADE_OPTIONS: List[str] = [f"Grade {i}" for i in range(1, 13)]

SUBJECT_CATALOG: List[Dict[str, Any]] = [
    {"id": "English", "label": "English", "cover_motifs": "open storybooks, alphabet blocks, quill, reading nook", "diagram_focus": "story scenes & vocabulary cards"},
    {"id": "Mathematics", "label": "Mathematics", "cover_motifs": "geometric shapes, numbers, ruler, compass, clean equations", "diagram_focus": "geometric diagrams, number lines & step-by-step grids"},
    {"id": "Abacus", "label": "Abacus", "cover_motifs": "wooden abacus frame with colorful counting beads and numerals", "diagram_focus": "abacus bead configurations and place-value boards"},
    {"id": "Science", "label": "Science", "cover_motifs": "magnifier, telescope, planets, green leaves, safe lab flasks", "diagram_focus": "labeled concept diagrams and safe observation scenes"},
    {"id": "Physics", "label": "Physics", "cover_motifs": "prism light beam, pendulum, magnet, orbits, vector arrows", "diagram_focus": "force vectors, optics, circuits & labeled schematics"},
    {"id": "Chemistry", "label": "Chemistry", "cover_motifs": "atomic orbitals, crystal lattices, Erlenmeyer flasks, periodic tiles", "diagram_focus": "molecular structures, reaction cycles & lab apparatus"},
    {"id": "Biology", "label": "Biology", "cover_motifs": "botanical leaves, DNA helix, cells, microscope, ecosystem", "diagram_focus": "annotated biological diagrams and life cycles"},
    {"id": "Computer Science", "label": "Computer Science", "cover_motifs": "logic blocks, binary patterns, flowchart nodes, tidy code screen", "diagram_focus": "flowcharts, data structures & algorithm step diagrams"},
    {"id": "Social Science", "label": "Social Science", "cover_motifs": "globe, community landmarks, compass rose, heritage columns", "diagram_focus": "civic charts, timelines & regional maps"},
    {"id": "History", "label": "History", "cover_motifs": "historical scroll, classical arches, compass, timeline artifacts", "diagram_focus": "illustrated timelines & historical artifacts"},
    {"id": "Geography", "label": "Geography", "cover_motifs": "globe, mountain ranges, river delta, compass rose, climate zones", "diagram_focus": "topographic maps, water cycle & earth layers"},
    {"id": "General Knowledge", "label": "General Knowledge", "cover_motifs": "curious globe, puzzle pieces, lightbulb, encyclopedic icons", "diagram_focus": "infographic fact cards & visual explorers"},
]

SUBJECT_OPTIONS: List[str] = [s["id"] for s in SUBJECT_CATALOG]


def get_subject_meta(subject: str) -> Dict[str, Any]:
    sub_low = (subject or "").strip().lower()
    for item in SUBJECT_CATALOG:
        if item["id"].lower() == sub_low or item["id"].lower() in sub_low:
            return item
    return SUBJECT_CATALOG[-1]


def get_grade_min_body_pt(grade: str, age_group: str = "") -> float:
    """Returns minimum body font size in pt; scaled cleanly for readable A4 print."""
    combined = f"{grade} {age_group}".lower()
    if any(k in combined for k in ("grade 1", "grade 2", "class 1", "class 2", "1-2", "5-7", "6-8", "kindergarten")):
        return 11.5
    if any(k in combined for k in ("grade 3", "grade 4", "class 3", "class 4", "3-4", "8-9", "primary")):
        return 11.0
    if any(k in combined for k in ("grade 5", "grade 6", "class 5", "class 6", "5-6", "10-12")):
        return 10.5
    return 10.0


def resolve_logo_position(book: Any) -> str:
    """Returns 'footer' by default (clean built-in footer space) or the user's explicit manual corner."""
    cfg = getattr(book, "config", None)
    logo = getattr(cfg, "logo", None)
    if logo is None:
        return "footer"
    pos_raw = getattr(logo, "position", "footer")
    pos_val = pos_raw.value if hasattr(pos_raw, "value") else str(pos_raw)
    if getattr(logo, "mode", "auto") == "manual" and pos_val in (
        "footer",
        "top_left",
        "top_right",
        "bottom_left",
        "bottom_right",
    ):
        return pos_val
    return "footer"


def default_typography_dict(grade: str = "Grade 1", heading_font: str = "Fredoka", body_font: str = "Andika") -> Dict[str, Any]:
    """Default TypographySettings matching the measured MI WAY Claude reference workbook (Fredoka + Andika scaled cleanly to A4)."""
    g_low = (grade or "").lower()
    if any(k in g_low for k in ("1", "2", "kindergarten")):
        body_pt = 13.5
    elif any(k in g_low for k in ("3", "4", "primary")):
        body_pt = 12.5
    elif any(k in g_low for k in ("5", "6")):
        body_pt = 11.5
    else:
        body_pt = 11.0
    return {
        "cover_title": {"font_family": heading_font, "font_size": 30.0, "font_weight": "700", "line_height": 1.15, "letter_spacing": -0.01, "text_align": "center", "paragraph_spacing_mm": 3.0},
        "cover_subtitle": {"font_family": body_font, "font_size": 14.0, "font_weight": "700", "line_height": 1.35, "letter_spacing": 0.0, "text_align": "center", "paragraph_spacing_mm": 3.0},
        "cover_meta": {"font_family": heading_font, "font_size": 12.0, "font_weight": "600", "line_height": 1.25, "letter_spacing": 0.02, "text_align": "center", "paragraph_spacing_mm": 2.0},
        "cover_author": {"font_family": body_font, "font_size": 10.5, "font_weight": "normal", "line_height": 1.3, "letter_spacing": 0.01, "text_align": "center", "paragraph_spacing_mm": 2.0},
        "chapter_title": {"font_family": heading_font, "font_size": 26.0, "font_weight": "700", "line_height": 1.18, "letter_spacing": 0.0, "text_align": "left", "paragraph_spacing_mm": 2.5},
        "section_heading": {"font_family": body_font, "font_size": 16.5, "font_weight": "700", "line_height": 1.3, "letter_spacing": 0.0, "text_align": "left", "paragraph_spacing_mm": 2.0},
        "subheading": {"font_family": body_font, "font_size": 14.5, "font_weight": "700", "line_height": 1.35, "letter_spacing": 0.0, "text_align": "left", "paragraph_spacing_mm": 1.5},
        "body": {"font_family": body_font, "font_size": body_pt, "font_weight": "normal", "line_height": 1.48, "letter_spacing": 0.0, "text_align": "left", "paragraph_spacing_mm": 2.5},
        "paragraph": {"font_family": body_font, "font_size": body_pt, "font_weight": "normal", "line_height": 1.48, "letter_spacing": 0.0, "text_align": "left", "paragraph_spacing_mm": 2.5},
        "bullet_list": {"font_family": body_font, "font_size": body_pt, "font_weight": "normal", "line_height": 1.48, "letter_spacing": 0.0, "text_align": "left", "paragraph_spacing_mm": 1.8},
        "numbered_list": {"font_family": body_font, "font_size": body_pt, "font_weight": "normal", "line_height": 1.48, "letter_spacing": 0.0, "text_align": "left", "paragraph_spacing_mm": 1.8},
        "question": {"font_family": body_font, "font_size": body_pt, "font_weight": "700", "line_height": 1.45, "letter_spacing": 0.0, "text_align": "left", "paragraph_spacing_mm": 2.0},
        "answer": {"font_family": body_font, "font_size": max(10.5, body_pt - 1.0), "font_weight": "normal", "line_height": 1.42, "letter_spacing": 0.0, "text_align": "left", "paragraph_spacing_mm": 1.5},
        "math_expression": {"font_family": heading_font, "font_size": round(body_pt + 0.5, 1), "font_weight": "700", "line_height": 1.45, "letter_spacing": 0.02, "text_align": "left", "paragraph_spacing_mm": 2.0},
        "definition": {"font_family": body_font, "font_size": max(10.5, body_pt - 1.0), "font_weight": "normal", "line_height": 1.45, "letter_spacing": 0.0, "text_align": "left", "paragraph_spacing_mm": 1.8},
        "activity": {"font_family": body_font, "font_size": body_pt, "font_weight": "normal", "line_height": 1.45, "letter_spacing": 0.0, "text_align": "left", "paragraph_spacing_mm": 2.0},
        "caption": {"font_family": body_font, "font_size": 9.5, "font_weight": "normal", "line_height": 1.35, "letter_spacing": 0.01, "text_align": "center", "paragraph_spacing_mm": 1.5},
        "table": {"font_family": body_font, "font_size": max(10.5, body_pt - 1.0), "font_weight": "normal", "line_height": 1.35, "letter_spacing": 0.0, "text_align": "left", "paragraph_spacing_mm": 1.8},
        "header": {"font_family": heading_font, "font_size": 10.0, "font_weight": "600", "line_height": 1.25, "letter_spacing": 0.02, "text_align": "left", "paragraph_spacing_mm": 1.0},
        "footer": {"font_family": body_font, "font_size": 9.0, "font_weight": "normal", "line_height": 1.35, "letter_spacing": 0.0, "text_align": "left", "paragraph_spacing_mm": 1.0},
        "page_number": {"font_family": heading_font, "font_size": 13.0, "font_weight": "700", "line_height": 1.1, "letter_spacing": 0.01, "text_align": "center", "paragraph_spacing_mm": 0.0},
        "toc": {"font_family": body_font, "font_size": body_pt, "font_weight": "700", "line_height": 1.45, "letter_spacing": 0.0, "text_align": "left", "paragraph_spacing_mm": 2.0},
    }


def _clamp(val: Any, lo: float, hi: float, default: float) -> float:
    try:
        return max(lo, min(hi, float(val)))
    except Exception:
        return default


def resolve_design_tokens(book: Any) -> Dict[str, Any]:
    """
    Resolves clamped design tokens for a BookProject, feeding reference_blueprint
    into spacing, margin, and typography scales rather than ad-hoc overrides.
    """
    cfg = book.config
    dims = cfg.dimensions
    bp = getattr(cfg, "reference_blueprint", None) or {}
    theme = get_theme(cfg.theme_id, cfg.primary_color, cfg.secondary_color)

    min_grade_pt = get_grade_min_body_pt(cfg.grade, cfg.age_group)
    raw_body_pt = bp.get("body_font_size") if bp.get("body_font_size") is not None else cfg.body_font_size
    body_pt = max(min_grade_pt, _clamp(raw_body_pt, 10.0, 18.0, min_grade_pt))

    margin_top = _clamp(bp.get("margin_top_mm", dims.margin_top_mm), 8.0, 25.0, 14.0)
    margin_bottom = _clamp(bp.get("margin_bottom_mm", dims.margin_bottom_mm), 8.0, 25.0, 14.0)
    margin_outer = _clamp(bp.get("margin_outer_mm", dims.margin_outer_mm), 8.0, 25.0, 14.0)
    margin_inner = _clamp(bp.get("margin_inner_mm", dims.margin_inner_mm), 8.0, 25.0, 18.0)
    # Mirrored binding: inner margin should always be at least 2mm larger than outer margin (clamped <=25mm)
    if margin_inner < margin_outer + 2.0:
        margin_inner = min(25.0, margin_outer + 4.0)

    line_height = _clamp(bp.get("line_height", LINE_HEIGHTS["relaxed"]), 1.35, 1.95, LINE_HEIGHTS["relaxed"])

    return {
        "theme": theme,
        "spacing_mm": dict(SPACING_SCALE_MM),
        "type_scale_pt": {
            **TYPE_SCALE_PT,
            "body": body_pt,
            "h1": max(TYPE_SCALE_PT["h1"], round(body_pt * 1.45, 1)),
            "h2": max(TYPE_SCALE_PT["h2"], round(body_pt * 1.15, 1)),
        },
        "line_height": line_height,
        "section_gap_mm": SPACING_SCALE_MM["sm"] if _clamp(bp.get("section_gap_px", 14), 8, 24, 14) <= 10 else SPACING_SCALE_MM["md"],
        "margins_mm": {
            "top": margin_top,
            "bottom": margin_bottom,
            "inner": margin_inner,
            "outer": margin_outer,
        },
        "header_style": bp.get("header_style", "banner") if bp.get("header_style") in ("banner", "minimal_line", "pill") else "banner",
        "border_enabled": bool(bp.get("border_enabled", True)),
        "preferred_layout": bp.get("preferred_layout", "auto"),
    }
