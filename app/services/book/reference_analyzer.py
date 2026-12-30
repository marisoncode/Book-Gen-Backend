from __future__ import annotations

import base64
import json
import logging
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import settings
from app.schemas.book import BookProject

logger = logging.getLogger(__name__)

PT_TO_MM = 25.4 / 72.0


def _clamp_float(val: Any, lo: float, hi: float, default: float) -> float:
    try:
        num = float(val)
        return round(max(lo, min(hi, num)), 2)
    except Exception:
        return default


def _int_color_to_hex(color_int: int) -> str:
    r = (color_int >> 16) & 0xFF
    g = (color_int >> 8) & 0xFF
    b = color_int & 0xFF
    return f"#{r:02X}{g:02X}{b:02X}"


def _is_neutral_color(hex_color: str) -> bool:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return True
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return max(r, g, b) - min(r, g, b) < 25


def _infer_pdf_page_type(page_idx: int, text: str) -> str:
    low = (text or "").lower()
    if page_idx == 0 and len(low.split()) < 60:
        return "cover"
    if "table of contents" in low or ("contents" in low and low.count("...") >= 2):
        return "toc"
    if any(k in low for k in ("multiple choice", "choose the correct", "quiz", "a)", "b)")):
        return "quiz"
    if any(k in low for k in ("fill in the blank", "match the", "activity", "word search")):
        return "activity"
    return "lesson"


def extract_pdf_styles_deterministic(data: bytes) -> Dict[str, Any]:
    """
    Deterministically extracts fonts, sizes, colors, margins, and per-page-type
    styles from PDF bytes using PyMuPDF (fitz), with all values clamped.
    """
    import pymupdf

    doc = pymupdf.open(stream=data, filetype="pdf")
    try:
        all_body_sizes: Counter[float] = Counter()
        all_fonts: Counter[str] = Counter()
        all_heading_fonts: Counter[str] = Counter()
        all_accent_colors: Counter[str] = Counter()
        margins_top: List[float] = []
        margins_bot: List[float] = []
        margins_in: List[float] = []
        margins_out: List[float] = []
        orientations: Counter[str] = Counter()
        per_page_type: Dict[str, Dict[str, Any]] = {}

        for page_idx in range(min(len(doc), 10)):
            page = doc[page_idx]
            rect = page.rect
            pw, ph = float(rect.width), float(rect.height)
            orientations["landscape" if pw > ph else "portrait"] += 1

            p_dict = page.get_text("dict")
            page_text_parts: List[str] = []
            p_sizes: Counter[float] = Counter()
            p_fonts: Counter[str] = Counter()
            p_colors: Counter[str] = Counter()
            min_x0, min_y0, max_x1, max_y1 = pw, ph, 0.0, 0.0
            has_bbox = False

            for blk in p_dict.get("blocks", []):
                if blk.get("type") != 0:
                    continue
                for line in blk.get("lines", []):
                    for span in line.get("spans", []):
                        txt = (span.get("text") or "").strip()
                        if not txt:
                            continue
                        page_text_parts.append(txt)
                        sz = round(float(span.get("size") or 11.0), 1)
                        font_raw = str(span.get("font") or "").split("+")[-1].split("-")[0].strip()
                        col_hex = _int_color_to_hex(int(span.get("color") or 0))
                        w = len(txt)

                        p_sizes[sz] += w
                        all_body_sizes[sz] += w
                        if font_raw:
                            p_fonts[font_raw] += w
                            all_fonts[font_raw] += w
                            if sz >= 14.0:
                                all_heading_fonts[font_raw] += w
                        if not _is_neutral_color(col_hex):
                            p_colors[col_hex] += w
                            all_accent_colors[col_hex] += w

                        bx0, by0, bx1, by1 = span.get("bbox", (0, 0, 0, 0))
                        if bx1 > bx0 and by1 > by0:
                            has_bbox = True
                            min_x0 = min(min_x0, bx0)
                            min_y0 = min(min_y0, by0)
                            max_x1 = max(max_x1, bx1)
                            max_y1 = max(max_y1, by1)

            if has_bbox:
                mt = _clamp_float(min_y0 * PT_TO_MM, 8.0, 25.0, 15.0)
                mb = _clamp_float((ph - max_y1) * PT_TO_MM, 8.0, 25.0, 15.0)
                ml = _clamp_float(min_x0 * PT_TO_MM, 8.0, 25.0, 16.0)
                mr = _clamp_float((pw - max_x1) * PT_TO_MM, 8.0, 25.0, 16.0)
                margins_top.append(mt)
                margins_bot.append(mb)
                if page_idx % 2 == 0:  # recto / odd 1-based page
                    margins_in.append(ml)
                    margins_out.append(mr)
                else:
                    margins_in.append(mr)
                    margins_out.append(ml)

            ptype = _infer_pdf_page_type(page_idx, " ".join(page_text_parts))
            if p_sizes and ptype not in per_page_type:
                body_pt = _clamp_float(p_sizes.most_common(1)[0][0], 10.0, 18.0, 11.0)
                per_page_type[ptype] = {
                    "body_font_size": body_pt,
                    "body_font": p_fonts.most_common(1)[0][0] if p_fonts else "Segoe UI",
                    "primary_color": p_colors.most_common(1)[0][0] if p_colors else None,
                    "margin_top_mm": margins_top[-1] if margins_top else 15.0,
                    "margin_bottom_mm": margins_bot[-1] if margins_bot else 15.0,
                }

        def _avg(vals: List[float], default: float) -> float:
            return _clamp_float(sum(vals) / len(vals), 8.0, 25.0, default) if vals else default

        body_sz = _clamp_float(
            all_body_sizes.most_common(1)[0][0] if all_body_sizes else 11.0,
            10.0,
            18.0,
            11.0,
        )
        accent_list = [c for c, _ in all_accent_colors.most_common(2)]
        result: Dict[str, Any] = {
            "recommended_orientation": orientations.most_common(1)[0][0] if orientations else "portrait",
            "margin_top_mm": _avg(margins_top, 15.0),
            "margin_bottom_mm": _avg(margins_bot, 15.0),
            "margin_inner_mm": _avg(margins_in, 16.0),
            "margin_outer_mm": _avg(margins_out, 14.0),
            "body_font_size": body_sz,
            "body_font": all_fonts.most_common(1)[0][0] if all_fonts else None,
            "heading_font": (
                all_heading_fonts.most_common(1)[0][0]
                if all_heading_fonts
                else (all_fonts.most_common(1)[0][0] if all_fonts else None)
            ),
            "primary_color": accent_list[0] if accent_list else None,
            "secondary_color": accent_list[1] if len(accent_list) > 1 else None,
            "per_page_type_styles": per_page_type,
            "provider": "pymupdf",
        }
        return {k: v for k, v in result.items() if v is not None}
    finally:
        doc.close()


async def analyze_reference_layout(
    book: BookProject,
    filename: str,
    data: bytes,
) -> Dict[str, Any]:
    """
    Analyzes an uploaded sample reference (PDF or image):
    - For PDFs: extracts fonts, sizes, colors, margins, and per-page-type styles deterministically via PyMuPDF.
    - Uses Gemini Vision only for raster images or subjective layout/style hints.
    All numeric values are clamped.
    """
    ext = Path(filename).suffix.lower()
    blueprint: Dict[str, Any] = {
        "reference_filename": filename,
        "recommended_orientation": book.config.dimensions.orientation,
        "margin_top_mm": _clamp_float(book.config.dimensions.margin_top_mm, 8.0, 25.0, 15.0),
        "margin_bottom_mm": _clamp_float(book.config.dimensions.margin_bottom_mm, 8.0, 25.0, 15.0),
        "margin_inner_mm": _clamp_float(book.config.dimensions.margin_inner_mm, 8.0, 25.0, 16.0),
        "margin_outer_mm": _clamp_float(book.config.dimensions.margin_outer_mm, 8.0, 25.0, 14.0),
        "line_height": 1.65,
        "body_font_size": _clamp_float(book.config.body_font_size, 10.0, 18.0, 11.0),
        "preferred_layout": "auto",
        "header_style": "banner",
        "border_enabled": True,
        "section_gap_px": 14,
        "heading_font": book.config.heading_font,
        "body_font": book.config.body_font,
        "primary_color": book.config.primary_color,
        "secondary_color": book.config.secondary_color,
        "per_page_type_styles": {},
        "layout_notes": "Clean educational layout with balanced margins and spacing.",
        "provider": "local",
    }

    deterministic_keys: set[str] = set()
    if ext == ".pdf":
        try:
            pdf_styles = extract_pdf_styles_deterministic(data)
            blueprint.update(pdf_styles)
            deterministic_keys.update(pdf_styles.keys())
        except Exception as exc:
            logger.warning("PyMuPDF deterministic PDF analysis failed: %s", exc)

    mime_map = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".pdf": "application/pdf",
    }
    mime = mime_map.get(ext)
    if mime and settings.GEMINI_API_KEY.strip():
        b64 = base64.b64encode(data[:8 * 1024 * 1024]).decode("ascii")
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{settings.DEFAULT_GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
        )
        if ext == ".pdf":
            prompt = (
                "Visually inspect this sample PDF book for subjective layout style only. "
                "Return valid JSON with keys:\n"
                "- preferred_layout: one of 'top_visual', 'image_left', 'image_right', 'single_column'\n"
                "- header_style: one of 'banner', 'minimal_line', 'pill'\n"
                "- border_enabled: boolean\n"
                "- line_height: number (1.25 to 1.95)\n"
                "- section_gap_px: number (8 to 24)\n"
                "- layout_notes: short summary of visual style and spacing."
            )
        else:
            prompt = (
                "Visually inspect this sample book page image and extract its layout, spacing, and style. "
                "Return valid JSON with keys:\n"
                "- recommended_orientation: 'portrait' or 'landscape'\n"
                "- primary_color: hex string (e.g. '#1B7F5C')\n"
                "- secondary_color: hex string\n"
                "- margin_top_mm: number (8 to 25)\n"
                "- margin_bottom_mm: number (8 to 25)\n"
                "- margin_inner_mm: number (8 to 25)\n"
                "- margin_outer_mm: number (8 to 25)\n"
                "- line_height: number (1.25 to 1.95)\n"
                "- body_font_size: number in pt (10 to 18)\n"
                "- section_gap_px: number (8 to 24)\n"
                "- preferred_layout: one of 'top_visual', 'image_left', 'image_right', 'single_column'\n"
                "- header_style: one of 'banner', 'minimal_line', 'pill'\n"
                "- border_enabled: boolean\n"
                "- layout_notes: short summary of spacing, typography, and placement."
            )
        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"text": prompt},
                        {"inline_data": {"mime_type": mime, "data": b64}},
                    ],
                }
            ],
            "generationConfig": {"responseMimeType": "application/json"},
        }
        try:
            async with httpx.AsyncClient(timeout=35.0) as client:
                resp = await client.post(url, json=payload)
                if resp.status_code == 200:
                    txt = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                    parsed = json.loads(txt)
                    if isinstance(parsed, dict):
                        for k, v in parsed.items():
                            # Never let Gemini Vision overwrite deterministic PyMuPDF measurements
                            if v is not None and k not in deterministic_keys:
                                blueprint[k] = v
                        blueprint["provider"] = "pymupdf+gemini_vision" if deterministic_keys else "gemini_vision"
        except Exception as exc:
            logger.warning("Reference layout vision analysis failed: %s", exc)

    # Clamp all final numeric values
    blueprint["margin_top_mm"] = _clamp_float(blueprint.get("margin_top_mm"), 8.0, 25.0, 15.0)
    blueprint["margin_bottom_mm"] = _clamp_float(blueprint.get("margin_bottom_mm"), 8.0, 25.0, 15.0)
    blueprint["margin_inner_mm"] = _clamp_float(blueprint.get("margin_inner_mm"), 8.0, 25.0, 16.0)
    blueprint["margin_outer_mm"] = _clamp_float(blueprint.get("margin_outer_mm"), 8.0, 25.0, 14.0)
    blueprint["line_height"] = _clamp_float(blueprint.get("line_height"), 1.25, 1.95, 1.65)
    blueprint["body_font_size"] = _clamp_float(blueprint.get("body_font_size"), 10.0, 18.0, 11.0)
    blueprint["section_gap_px"] = int(_clamp_float(blueprint.get("section_gap_px"), 8.0, 24.0, 14.0))
    if blueprint.get("preferred_layout") not in ("top_visual", "image_left", "image_right", "single_column"):
        blueprint["preferred_layout"] = "auto"
    if blueprint.get("header_style") not in ("banner", "minimal_line", "pill"):
        blueprint["header_style"] = "banner"

    return blueprint
