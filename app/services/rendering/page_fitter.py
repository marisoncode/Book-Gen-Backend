from __future__ import annotations

import gc
import logging
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.schemas.book import BlockType, BookProject, ContentBlock, PageData, PageType
from app.services.book.migration import migrate_page_to_blocks
from app.services.design.themes import get_grade_min_body_pt, resolve_design_tokens
from app.services.export.pdf_exporter import _CHROMIUM_LOCK, launch_playwright_browser
from app.services.rendering.html_book_renderer import render_page_html

logger = logging.getLogger(__name__)

MAX_FIT_ITERATIONS = 5
UNDERFILL_THRESHOLD = 0.72  # >28% blank space in .page-body


def _measure_page_metrics(
    pw_page,
    book: BookProject,
    page: PageData,
    all_pages: List[PageData],
    project_dir: Optional[Path],
) -> Dict[str, Any]:
    html_str = render_page_html(book, page, all_pages=all_pages, project_dir=project_dir)
    pw_page.set_content(html_str, wait_until="load")
    return pw_page.evaluate(
        """async () => {
            await document.fonts.ready;
            const imgs = Array.from(document.images || []);
            await Promise.all(imgs.map(img => img.complete ? Promise.resolve() : new Promise(res => {
                img.addEventListener('load', res, { once: true });
                img.addEventListener('error', res, { once: true });
            })));
            const sec = document.querySelector('.book-page');
            const inner = document.querySelector('.book-page-inner');
            const header = document.querySelector('.page-header');
            const body = document.querySelector('.page-body');
            const footer = document.querySelector('.page-footer');
            if (!sec) return { overflow: false, scrollHeight: 0, clientHeight: 0, usedRatio: 1.0, defects: [] };

            const scrollH = sec.scrollHeight;
            const clientH = sec.clientHeight;
            const secRect = sec.getBoundingClientRect();
            const innerRect = (inner || sec).getBoundingClientRect();
            const defects = [];

            const pageOverflow = scrollH > clientH + 2;
            if (pageOverflow) defects.push('page_height_overflow');

            let bodyOverflow = false;
            let imageOverflow = false;
            let headerFooterCollision = false;
            let elementOverlap = false;
            let bodyUsedRatio = 1.0;

            if (body) {
                const bodyRect = body.getBoundingClientRect();
                if (body.scrollHeight > body.clientHeight + 2) {
                    bodyOverflow = true;
                    defects.push('body_scroll_overflow');
                }
                const children = Array.from(body.children);
                let maxB = bodyRect.top;
                const childRects = [];
                for (const ch of children) {
                    const r = ch.getBoundingClientRect();
                    if (r.width > 0 && r.height > 0) childRects.push(r);
                    if (r.bottom > bodyRect.bottom + 2 || r.right > innerRect.right + 2 || r.left < innerRect.left - 2) {
                        bodyOverflow = true;
                        defects.push('child_outside_body');
                    }
                }
                const leafEls = Array.from(body.querySelectorAll(
                    'p, li, h1, h2, h3, h4, img, svg, .callout, .mcq-item, .activity-card, .match-grid, .toc-row, .ws-table, .data-table, .accent-section, .media-frame'
                ));
                for (const el of leafEls) {
                    const lr = el.getBoundingClientRect();
                    if (lr.width > 0 && lr.height > 0 && lr.bottom > maxB) {
                        maxB = lr.bottom;
                    }
                }
                if (leafEls.length === 0) {
                    for (const r of childRects) {
                        if (r.bottom > maxB) maxB = r.bottom;
                    }
                }
                for (let i = 0; i < childRects.length; i++) {
                    for (let j = i + 1; j < childRects.length; j++) {
                        const a = childRects[i], b = childRects[j];
                        const ox = Math.min(a.right, b.right) - Math.max(a.left, b.left);
                        const oy = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
                        if (ox > 4 && oy > 4) {
                            elementOverlap = true;
                            defects.push('sibling_overlap');
                        }
                    }
                }
                if (header) {
                    const hr = header.getBoundingClientRect();
                    if (bodyRect.top < hr.bottom - 1) {
                        headerFooterCollision = true;
                        defects.push('header_body_collision');
                    }
                }
                if (footer) {
                    const fr = footer.getBoundingClientRect();
                    if (fr.top < maxB - 1 || fr.bottom > innerRect.bottom + 2) {
                        headerFooterCollision = true;
                        defects.push('footer_collision');
                    }
                }
                for (const img of Array.from(body.querySelectorAll('img, svg'))) {
                    const ir = img.getBoundingClientRect();
                    if (ir.bottom > bodyRect.bottom + 2 || ir.right > innerRect.right + 2) {
                        imageOverflow = true;
                        defects.push('image_overflow');
                    }
                }
                const logoEl = sec.querySelector('.academy-logo');
                if (logoEl) {
                    const lr = logoEl.getBoundingClientRect();
                    for (const zone of [header, body, footer].filter(Boolean)) {
                        const zr = zone.getBoundingClientRect();
                        const ox = Math.min(lr.right, zr.right) - Math.max(lr.left, zr.left);
                        const oy = Math.min(lr.bottom, zr.bottom) - Math.max(lr.top, zr.top);
                        if (ox > 4 && oy > 4) {
                            headerFooterCollision = true;
                            defects.push('logo_collision');
                        }
                    }
                }
                const bodyAvail = Math.max(1, bodyRect.height);
                bodyUsedRatio = (maxB - bodyRect.top) / bodyAvail;
            }
            const overflow = pageOverflow || bodyOverflow || imageOverflow || headerFooterCollision || elementOverlap;
            return {
                overflow,
                pageOverflow,
                bodyOverflow,
                imageOverflow,
                headerFooterCollision,
                elementOverlap,
                defects: Array.from(new Set(defects)),
                scrollHeight: scrollH,
                clientHeight: clientH,
                usedRatio: Number(bodyUsedRatio.toFixed(3)),
            };
        }"""
    )


def _next_alternative_layout(page: PageData) -> Optional[str]:
    """Switches overflowing page to an alternative layout template before shrinking/splitting."""
    meta = dict(page.metadata or {})
    tried = set(meta.get("tried_layouts") or [])
    current = (meta.get("preferred_layout") or "auto").lower()
    tried.add(current)

    has_aside = any(b.slot == "aside" for b in page.blocks)
    candidates = ["split_2col", "hero_top", "text_focus"] if has_aside else ["text_focus", "activity_grid"]
    for cand in candidates:
        if cand not in tried:
            tried.add(cand)
            meta["preferred_layout"] = cand
            meta["tried_layouts"] = sorted(tried)
            page.metadata = meta
            return cand
    return None


def _split_page_blocks(page: PageData) -> Optional[PageData]:
    """Splits overflowing blocks—or a long single paragraph/list block—into a continuation PageData without losing text."""
    if len(page.blocks) >= 2:
        aside_blocks = [b for b in page.blocks if b.slot == "aside"]
        non_aside = [b for b in page.blocks if b.slot != "aside"]
        if len(non_aside) >= 2:
            mid = max(1, len(non_aside) // 2)
            stay = aside_blocks + non_aside[:mid]
            overflow_blocks = non_aside[mid:]
            page.blocks = stay
        else:
            mid = max(1, len(page.blocks) // 2)
            overflow_blocks = page.blocks[mid:]
            page.blocks = page.blocks[:mid]
        cont = page.model_copy(deep=True)
        cont.page_id = f"page_{uuid.uuid4().hex[:8]}"
        cont.title = f"{page.title} (Continued)"
        cont.blocks = overflow_blocks
        cont.metadata = {**(cont.metadata or {}), "split_from": page.page_id, "preferred_layout": "text_focus"}
        return cont

    # Single long block (e.g. a multi-paragraph story or large quiz list): split cleanly at paragraph/item boundary
    if len(page.blocks) == 1:
        blk = page.blocks[0]
        if blk.block_type == BlockType.PARAGRAPH and (blk.text or "").strip():
            paras = [p.strip() for p in blk.text.split("\n\n") if p.strip()]
            if len(paras) >= 2:
                mid = max(1, len(paras) // 2)
                blk.text = "\n\n".join(paras[:mid])
                cont_blk = blk.model_copy(deep=True)
                cont_blk.block_id = f"{blk.block_id}_cont"
                cont_blk.text = "\n\n".join(paras[mid:])
                cont = page.model_copy(deep=True)
                cont.page_id = f"page_{uuid.uuid4().hex[:8]}"
                cont.title = f"{page.title} (Continued)"
                cont.blocks = [cont_blk]
                cont.metadata = {**(cont.metadata or {}), "split_from": page.page_id, "preferred_layout": "text_focus"}
                return cont
            words = blk.text.split()
            if len(words) >= 40:
                mid_w = len(words) // 2
                blk.text = " ".join(words[:mid_w])
                cont_blk = blk.model_copy(deep=True)
                cont_blk.block_id = f"{blk.block_id}_cont"
                cont_blk.text = " ".join(words[mid_w:])
                cont = page.model_copy(deep=True)
                cont.page_id = f"page_{uuid.uuid4().hex[:8]}"
                cont.title = f"{page.title} (Continued)"
                cont.blocks = [cont_blk]
                cont.metadata = {**(cont.metadata or {}), "split_from": page.page_id, "preferred_layout": "text_focus"}
                return cont
        if blk.items and len(blk.items) >= 2:
            mid = max(1, len(blk.items) // 2)
            tail = blk.items[mid:]
            blk.items = blk.items[:mid]
            cont_blk = blk.model_copy(deep=True)
            cont_blk.block_id = f"{blk.block_id}_cont"
            cont_blk.items = tail
            cont = page.model_copy(deep=True)
            cont.page_id = f"page_{uuid.uuid4().hex[:8]}"
            cont.title = f"{page.title} (Continued)"
            cont.blocks = [cont_blk]
            cont.metadata = {**(cont.metadata or {}), "split_from": page.page_id}
            return cont
    return None


def _enlarge_underfilled_page(page: PageData) -> Optional[str]:
    """Enlarges image_slot, relaxes spacing/typography, and distributes blocks across the page."""
    size_order = ["sm", "md", "lg", "full"]
    for blk in page.blocks:
        if blk.block_type == BlockType.IMAGE_SLOT and blk.slot_size in ("sm", "md"):
            next_sz = size_order[size_order.index(blk.slot_size) + 1]
            blk.slot_size = next_sz
            return f"enlarged image_slot '{blk.block_id}' to {next_sz}"
    meta = dict(page.metadata or {})
    if meta.get("body_justify") != "space-between":
        meta["body_justify"] = "space-between"
        meta["section_gap_override_mm"] = max(float(meta.get("section_gap_override_mm", 6.0)), 10.0)
        meta["line_height_override"] = max(float(meta.get("line_height_override", 1.6)), 1.75)
        page.metadata = meta
        return "distributed page blocks vertically (space-between, gap=10mm, lh=1.75)"
    cur_pt = float(meta.get("font_size_override_pt", 11.5))
    if cur_pt < 13.5:
        meta["font_size_override_pt"] = min(13.5, round(cur_pt + 1.0, 1))
        for blk in page.blocks:
            if blk.block_type == BlockType.PARAGRAPH and blk.slot_size in ("sm", "md"):
                blk.slot_size = "lg"
        page.metadata = meta
        return f"increased body font to {meta['font_size_override_pt']}pt"
    return None


def fit_pages_with_playwright(
    book: BookProject,
    pages: List[PageData],
    project_dir: Optional[Path] = None,
) -> Tuple[List[PageData], List[str]]:
    """
    Measures every page in Playwright Chromium and applies bounded (<=3 iterations/page)
    auto-fixes for overflow and >35% underfill. Returns (fitted_pages, fit_logs).
    """
    if not pages:
        return pages, []

    tokens = resolve_design_tokens(book)
    min_pt = get_grade_min_body_pt(book.config.grade, book.config.age_group)
    base_pt = float(tokens["type_scale_pt"]["body"])
    base_gap = float(tokens["section_gap_mm"])
    base_lh = float(tokens["line_height"])

    fit_logs: List[str] = []
    fitted: List[PageData] = [migrate_page_to_blocks(p) for p in pages]

    from playwright.sync_api import sync_playwright

    with _CHROMIUM_LOCK:
        with sync_playwright() as pw:
            browser = launch_playwright_browser(pw)
            try:
                pw_page = browser.new_page(viewport={"width": 900, "height": 1200})
                idx = 0
                while idx < len(fitted):
                    page = fitted[idx]
                    if page.page_type in (PageType.COVER, PageType.TABLE_OF_CONTENTS, PageType.BACK_COVER):
                        idx += 1
                        continue

                    meta = dict(page.metadata or {})
                    cur_pt = float(meta.get("font_size_override_pt", base_pt))
                    cur_gap = float(meta.get("section_gap_override_mm", base_gap))
                    cur_lh = float(meta.get("line_height_override", base_lh))

                    for it in range(1, MAX_FIT_ITERATIONS + 1):
                        metrics = _measure_page_metrics(pw_page, book, page, fitted, project_dir)
                        if metrics["overflow"]:
                            # Order: 1) alternative layout, 2) adjust spacing/typography (>= grade min), 3) split across pages (never truncate)
                            alt_layout = _next_alternative_layout(page)
                            if alt_layout:
                                msg = f"P{page.page_number} iter {it}: overflow ({metrics.get('defects')}) -> switched layout to {alt_layout}"
                                fit_logs.append(msg)
                                logger.info(msg)
                            elif cur_gap > 4.0 or cur_lh > 1.38:
                                cur_gap = 4.0
                                cur_lh = max(1.35, round(cur_lh - 0.15, 2))
                                meta["section_gap_override_mm"] = cur_gap
                                meta["line_height_override"] = cur_lh
                                page.metadata = meta
                                msg = f"P{page.page_number} iter {it}: overflow -> reduced spacing (gap={cur_gap}mm, lh={cur_lh})"
                                fit_logs.append(msg)
                                logger.info(msg)
                            elif cur_pt > min_pt:
                                cur_pt = max(min_pt, round(cur_pt - 1.0, 1))
                                meta["font_size_override_pt"] = cur_pt
                                page.metadata = meta
                                msg = f"P{page.page_number} iter {it}: overflow -> reduced font to {cur_pt}pt (min={min_pt}pt)"
                                fit_logs.append(msg)
                                logger.info(msg)
                            else:
                                cont = _split_page_blocks(page)
                                if cont is not None:
                                    fitted.insert(idx + 1, cont)
                                    msg = f"P{page.page_number} iter {it}: overflow -> split page into continuation (zero truncation)"
                                    fit_logs.append(msg)
                                    logger.info(msg)
                                break
                        elif metrics["usedRatio"] < UNDERFILL_THRESHOLD:
                            action = _enlarge_underfilled_page(page)
                            if action:
                                msg = f"P{page.page_number} iter {it}: underfill ({metrics['usedRatio']:.0%}) -> {action}"
                                fit_logs.append(msg)
                                logger.info(msg)
                            else:
                                break
                        else:
                            break
                    idx += 1
            finally:
                browser.close()
                gc.collect()

    # Re-number sequentially; printed page numbers start at 1 AFTER Cover & Table of Contents
    content_num = 1
    seen_toc = any(p.page_type == PageType.TABLE_OF_CONTENTS for p in fitted)
    after_front = not seen_toc
    for n_idx, p in enumerate(fitted, start=1):
        p.page_number = n_idx
        if p.page_type == PageType.COVER:
            p.display_page_number = "" if book.config.exclude_cover_numbering else str(n_idx)
        elif p.page_type == PageType.TABLE_OF_CONTENTS:
            p.display_page_number = ""
            after_front = True
        elif after_front:
            p.display_page_number = str(content_num)
            content_num += 1
        else:
            p.display_page_number = ""

    return fitted, fit_logs
