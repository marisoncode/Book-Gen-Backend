from __future__ import annotations

import base64
import json
import logging
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import httpx

from app.core.config import settings
from app.schemas.book import BlockType, BookProject, PageData, PageType
from app.services.book.migration import migrate_page_to_blocks
from app.services.design.themes import get_grade_min_body_pt, resolve_design_tokens
from app.services.export.pdf_exporter import launch_playwright_browser
from app.services.rendering.html_book_renderer import render_page_html

logger = logging.getLogger(__name__)

MAX_CRITIC_ITERATIONS = 2

RUBRIC_PROMPT = (
    "You are an expert educational book art director. Inspect this rendered page screenshot "
    "and score it 1-5 on: alignment, spacing_consistency, hierarchy, readability, similarity_to_reference.\n"
    "Return valid JSON ONLY:\n"
    "{\n"
    '  "scores": {"alignment": int, "spacing_consistency": int, "hierarchy": int, "readability": int, "similarity_to_reference": int},\n'
    '  "issues": [\n'
    '    {"category": "alignment|spacing_consistency|hierarchy|readability|similarity_to_reference", '
    '"action": "tighten_spacing|expand_spacing|increase_font|decrease_font|enlarge_image|shrink_image|shorten_text|none", '
    '"detail": str}\n'
    "  ]\n"
    "}\n"
    "Only list actionable issues where score <= 3."
)


def _call_gemini_vision_sync(png_bytes: bytes, book: BookProject, page: PageData) -> Optional[Dict[str, Any]]:
    api_key = settings.GEMINI_API_KEY.strip()
    if not api_key:
        return None
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.DEFAULT_GEMINI_MODEL}:generateContent?key={api_key}"
    )
    b64 = base64.b64encode(png_bytes).decode("ascii")
    ref_notes = (book.config.reference_blueprint or {}).get("layout_notes", "")
    context = (
        f"Target: {book.config.grade} ({book.config.age_group}), Page {page.page_number} ({page.page_type.value}). "
        f"Reference style notes: {ref_notes}"
    )
    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"text": f"{RUBRIC_PROMPT}\n{context}"},
                    {"inline_data": {"mime_type": "image/png", "data": b64}},
                ],
            }
        ],
        "generationConfig": {"responseMimeType": "application/json"},
    }
    try:
        with httpx.Client(timeout=35.0) as client:
            resp = client.post(url, json=payload)
            if resp.status_code == 200:
                txt = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                parsed = json.loads(txt)
                if isinstance(parsed, dict):
                    return parsed
    except Exception as exc:
        logger.warning("Gemini Vision critic call failed on P%d: %s", page.page_number, exc)
    return None


def _apply_critic_fix(page: PageData, action: str, min_pt: float, base_pt: float) -> Optional[str]:
    meta = dict(page.metadata or {})
    if action == "tighten_spacing":
        meta["section_gap_override_mm"] = 4.0
        meta["line_height_override"] = 1.4
        page.metadata = meta
        return "tightened spacing (gap=4mm, lh=1.4)"
    if action == "expand_spacing":
        meta["section_gap_override_mm"] = 12.0
        page.metadata = meta
        return "expanded spacing (gap=12mm)"
    if action == "increase_font":
        cur = float(meta.get("font_size_override_pt", base_pt))
        nxt = min(18.0, round(cur + 1.0, 1))
        if nxt > cur:
            meta["font_size_override_pt"] = nxt
            page.metadata = meta
            return f"increased font to {nxt}pt"
    if action == "decrease_font":
        cur = float(meta.get("font_size_override_pt", base_pt))
        nxt = max(min_pt, round(cur - 1.0, 1))
        if nxt < cur:
            meta["font_size_override_pt"] = nxt
            page.metadata = meta
            return f"decreased font to {nxt}pt"
    if action == "enlarge_image":
        order = ["sm", "md", "lg", "full"]
        for blk in page.blocks:
            if blk.block_type == BlockType.IMAGE_SLOT and blk.slot_size in ("sm", "md", "lg"):
                blk.slot_size = order[order.index(blk.slot_size) + 1]
                return f"enlarged image '{blk.block_id}' to {blk.slot_size}"
    if action == "shrink_image":
        order = ["sm", "md", "lg", "full"]
        for blk in page.blocks:
            if blk.block_type == BlockType.IMAGE_SLOT and blk.slot_size in ("md", "lg", "full"):
                blk.slot_size = order[order.index(blk.slot_size) - 1]
                return f"shrunk image '{blk.block_id}' to {blk.slot_size}"
    if action == "shorten_text":
        for blk in page.blocks:
            if blk.block_type == BlockType.PARAGRAPH and len((blk.text or "").split()) > 35:
                words = (blk.text or "").split()
                keep = max(25, int(len(words) * 0.8))
                blk.text = " ".join(words[:keep]).rstrip(" ,;") + "."
                return f"shortened paragraph '{blk.block_id}' to {keep} words"
    return None


def critique_and_fix_pages(
    book: BookProject,
    pages: List[PageData],
    project_dir: Optional[Path] = None,
    vision_fn: Optional[Callable[[bytes, BookProject, PageData], Optional[Dict[str, Any]]]] = None,
) -> Tuple[List[PageData], List[str]]:
    """
    Screenshots each unlocked content page in Playwright, sends it to Gemini Vision
    with the layout rubric, and applies up to MAX_CRITIC_ITERATIONS (2) fixes per page.
    """
    if not pages:
        return pages, []

    critic_call = vision_fn or _call_gemini_vision_sync
    tokens = resolve_design_tokens(book)
    min_pt = get_grade_min_body_pt(book.config.grade, book.config.age_group)
    base_pt = float(tokens["type_scale_pt"]["body"])

    migrated = [migrate_page_to_blocks(p) for p in pages]
    logs: List[str] = []

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = launch_playwright_browser(pw)
        try:
            pw_page = browser.new_page(viewport={"width": 900, "height": 1200})
            for page in migrated:
                if page.locked or page.page_type in (PageType.COVER, PageType.BACK_COVER):
                    continue
                for it in range(1, MAX_CRITIC_ITERATIONS + 1):
                    html_str = render_page_html(book, page, all_pages=migrated, project_dir=project_dir)
                    pw_page.set_content(html_str, wait_until="load")
                    pw_page.evaluate("() => document.fonts.ready")
                    png_bytes = pw_page.screenshot(type="png")
                    verdict = critic_call(png_bytes, book, page)
                    if not verdict or not isinstance(verdict, dict):
                        break
                    issues = [
                        i for i in (verdict.get("issues") or [])
                        if isinstance(i, dict) and i.get("action") and i.get("action") != "none"
                    ]
                    if not issues:
                        break
                    applied_any = False
                    for iss in issues[:2]:
                        desc = _apply_critic_fix(page, str(iss.get("action")), min_pt, base_pt)
                        if desc:
                            applied_any = True
                            msg = f"P{page.page_number} critic iter {it} ({iss.get('category')}): {desc}"
                            logs.append(msg)
                            logger.info(msg)
                    if not applied_any:
                        break
        finally:
            browser.close()

    return migrated, logs
