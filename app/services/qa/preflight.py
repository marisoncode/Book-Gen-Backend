from __future__ import annotations

import logging
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple
from urllib.parse import unquote, urlparse

from PIL import Image
from pydantic import BaseModel, Field

from app.schemas.book import BlockType, BookProject, PageData, PageType
from app.services.book.migration import migrate_page_to_blocks
from app.services.design.themes import get_grade_min_body_pt, resolve_design_tokens
from app.services.export.pdf_exporter import launch_playwright_browser
from app.services.rendering.html_book_renderer import render_page_html

logger = logging.getLogger(__name__)

MIN_PRINT_DPI = 300.0
WCAG_AA_NORMAL = 4.5
WCAG_AA_LARGE = 3.0


class QAIssue(BaseModel):
    severity: Literal["error", "warning", "info"]
    code: str
    category: Literal[
        "overflow",
        "safe_area",
        "typography",
        "contrast",
        "pagination",
        "image_dpi",
        "empty_page",
        "toc",
        "print_spec",
    ]
    page_number: Optional[int] = None
    page_id: Optional[str] = None
    message: str
    recommendation: str
    auto_fixable: bool = False


class PageQASummary(BaseModel):
    page_id: str
    page_number: int
    title: str
    page_type: str
    overflow: bool = False
    used_ratio: float = 1.0
    issues: List[QAIssue] = Field(default_factory=list)


class PreflightReport(BaseModel):
    book_id: str
    passed: bool
    total_pages: int
    error_count: int = 0
    warning_count: int = 0
    book_issues: List[QAIssue] = Field(default_factory=list)
    pages: List[PageQASummary] = Field(default_factory=list)
    checked_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


def _parse_color_rgb(color_str: str) -> Optional[Tuple[int, int, int]]:
    s = (color_str or "").strip()
    if s.startswith("#"):
        h = s.lstrip("#")
        if len(h) == 3:
            h = "".join(ch * 2 for ch in h)
        if len(h) >= 6:
            try:
                return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
            except ValueError:
                return None
    m = re.match(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)", s, re.I)
    if m:
        return int(m.group(1)), int(m.group(2)), int(m.group(3))
    return None


def _relative_luminance(rgb: Tuple[int, int, int]) -> float:
    def _lin(c: int) -> float:
        v = c / 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    r, g, b = rgb
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def compute_contrast_ratio(fg: str, bg: str) -> Optional[float]:
    fg_rgb = _parse_color_rgb(fg)
    bg_rgb = _parse_color_rgb(bg)
    if not fg_rgb or not bg_rgb:
        return None
    l1 = _relative_luminance(fg_rgb)
    l2 = _relative_luminance(bg_rgb)
    lighter, darker = max(l1, l2), min(l1, l2)
    return round((lighter + 0.05) / (darker + 0.05), 2)


def _resolve_local_image_path(src: str, project_dir: Optional[Path]) -> Optional[Path]:
    if not src or src.startswith("data:"):
        return None
    if src.startswith("file://"):
        parsed = urlparse(src)
        path_str = unquote(parsed.path)
        if path_str.startswith("/") and len(path_str) > 2 and path_str[2] == ":":
            path_str = path_str[1:]
        p = Path(path_str)
        return p if p.exists() else None
    if project_dir:
        candidate = (project_dir / src).resolve()
        if candidate.exists():
            return candidate
    return None


def _check_toc_consistency(pages: List[PageData]) -> List[QAIssue]:
    issues: List[QAIssue] = []
    title_to_page: Dict[str, int] = {}
    for p in pages:
        key = (p.title or "").strip().lower()
        if key and key not in title_to_page:
            title_to_page[key] = p.page_number

    for p in pages:
        if p.page_type != PageType.TABLE_OF_CONTENTS:
            continue
        for blk in p.blocks:
            if blk.block_type != BlockType.TOC_LIST:
                continue
            for entry in (blk.items or []):
                if not isinstance(entry, dict):
                    continue
                entry_title = str(entry.get("title") or "").strip()
                listed_page = entry.get("page")
                if not entry_title or listed_page is None:
                    continue
                try:
                    listed_num = int(str(listed_page).strip())
                except ValueError:
                    continue
                actual_num = title_to_page.get(entry_title.lower())
                if actual_num is None:
                    # Try matching against actual page number bounds
                    if listed_num < 1 or listed_num > len(pages):
                        issues.append(
                            QAIssue(
                                severity="error",
                                code="TOC_OUT_OF_RANGE",
                                category="toc",
                                page_number=p.page_number,
                                page_id=p.page_id,
                                message=f"TOC entry '{entry_title}' points to page {listed_num}, outside 1..{len(pages)}.",
                                recommendation="Regenerate or refresh Table of Contents.",
                            )
                        )
                elif actual_num != listed_num:
                    issues.append(
                        QAIssue(
                            severity="error",
                            code="TOC_PAGE_MISMATCH",
                            category="toc",
                            page_number=p.page_number,
                            page_id=p.page_id,
                            message=f"TOC lists '{entry_title}' on page {listed_num}, but it is actually on page {actual_num}.",
                            recommendation="Refresh TOC page numbers to match actual pages.",
                        )
                    )
    return issues


def _inspect_page_in_playwright(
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
            const body = document.querySelector('.page-body');
            if (!sec) {
                return {
                    overflow: false, outsideSafeArea: false, usedRatio: 1.0,
                    minFontPt: null, strandedHeading: null, widowOrphanSuspects: 0,
                    images: [], contrasts: [], bodyTextLen: 0
                };
            }

            const secRect = sec.getBoundingClientRect();
            const csSec = getComputedStyle(sec);
            const padT = parseFloat(csSec.paddingTop) || 0;
            const padR = parseFloat(csSec.paddingRight) || 0;
            const padB = parseFloat(csSec.paddingBottom) || 0;
            const padL = parseFloat(csSec.paddingLeft) || 0;
            const safeLeft = secRect.left + padL - 2;
            const safeRight = secRect.right - padR + 2;
            const safeTop = secRect.top + padT - 2;
            const safeBottom = secRect.bottom - padB + 2;

            let outsideSafeArea = false;
            let usedRatio = 1.0;
            let strandedHeading = null;
            let widowOrphanSuspects = 0;

            if (body) {
                const bodyRect = body.getBoundingClientRect();
                const children = Array.from(body.children).filter(el => {
                    const r = el.getBoundingClientRect();
                    return r.width > 0 && r.height > 0;
                });
                let maxB = bodyRect.top;
                for (let i = 0; i < children.length; i++) {
                    const ch = children[i];
                    const r = ch.getBoundingClientRect();
                    if (r.bottom > maxB) maxB = r.bottom;
                    if (r.left < safeLeft || r.right > safeRight || r.top < safeTop || r.bottom > safeBottom) {
                        outsideSafeArea = true;
                    }
                    const isHeading = ch.matches('h1, h2, h3, .block-heading, .accent-label');
                    if (isHeading && i === children.length - 1 && (bodyRect.bottom - r.bottom) < 55) {
                        strandedHeading = (ch.textContent || '').trim().slice(0, 60);
                    }
                }
                usedRatio = Number(((maxB - bodyRect.top) / Math.max(1, bodyRect.height)).toFixed(3));
            }

            const overflow = (sec.scrollHeight > sec.clientHeight + 2)
                || (sec.scrollWidth > sec.clientWidth + 2);

            // Minimum computed font size in pt (1px = 0.75pt)
            let minFontPt = 999;
            const textEls = sec.querySelectorAll('.prose, .prose p, .clean-list li, .callout, .mcq-q, .mcq-opts, .match-left, .match-right, .block-heading');
            const contrasts = [];
            for (const el of textEls) {
                const txt = (el.textContent || '').trim();
                if (!txt) continue;
                const cs = getComputedStyle(el);
                const pt = (parseFloat(cs.fontSize) || 16) * 0.75;
                if (pt < minFontPt) minFontPt = pt;

                // Find effective non-transparent background
                let bg = cs.backgroundColor;
                let cur = el.parentElement;
                while (cur && (!bg || bg === 'rgba(0, 0, 0, 0)' || bg === 'transparent')) {
                    bg = getComputedStyle(cur).backgroundColor;
                    cur = cur.parentElement;
                }
                if (!bg || bg === 'rgba(0, 0, 0, 0)' || bg === 'transparent') bg = 'rgb(255, 255, 255)';
                contrasts.push({
                    fg: cs.color,
                    bg: bg,
                    pt: Number(pt.toFixed(1)),
                    bold: parseInt(cs.fontWeight, 10) >= 700,
                    sample: txt.slice(0, 40)
                });
            }
            if (minFontPt === 999) minFontPt = null;

            // Check widow/orphan risk: paragraphs whose last line is very short relative to box
            const paras = sec.querySelectorAll('.prose p, .prose');
            for (const p of paras) {
                const cs = getComputedStyle(p);
                const lh = parseFloat(cs.lineHeight) || (parseFloat(cs.fontSize) * 1.4);
                const lines = Math.round(p.getBoundingClientRect().height / Math.max(1, lh));
                const words = (p.textContent || '').trim().split(/\\s+/).filter(Boolean);
                if (lines >= 3 && words.length > 8 && parseInt(cs.orphans || '0', 10) < 2) {
                    widowOrphanSuspects++;
                }
            }

            const imageInfos = imgs.map(img => {
                const r = img.getBoundingClientRect();
                // 96 CSS px = 1 inch
                return {
                    src: img.getAttribute('src') || '',
                    naturalWidth: img.naturalWidth || 0,
                    naturalHeight: img.naturalHeight || 0,
                    renderedWidthIn: Number((r.width / 96.0).toFixed(3)),
                    renderedHeightIn: Number((r.height / 96.0).toFixed(3)),
                    complete: img.complete
                };
            });

            const bodyTextLen = (body ? (body.innerText || '') : '').trim().length;
            return {
                overflow,
                outsideSafeArea,
                usedRatio,
                minFontPt: minFontPt === null ? null : Number(minFontPt.toFixed(1)),
                strandedHeading,
                widowOrphanSuspects,
                images: imageInfos,
                contrasts: contrasts.slice(0, 25),
                bodyTextLen
            };
        }"""
    )


def run_preflight_qa(
    book: BookProject,
    pages: List[PageData],
    project_dir: Optional[Path] = None,
) -> PreflightReport:
    """Runs automated preflight QA across every page and returns a structured report."""
    migrated = [migrate_page_to_blocks(p) for p in pages]
    tokens = resolve_design_tokens(book)
    grade_min_pt = get_grade_min_body_pt(book.config.grade, book.config.age_group)
    theme = tokens["theme"]

    book_issues: List[QAIssue] = []
    page_summaries: List[PageQASummary] = []

    if len(migrated) % 4 != 0:
        book_issues.append(
            QAIssue(
                severity="warning",
                code="PAGE_COUNT_NOT_DIVISIBLE_BY_4",
                category="print_spec",
                message=f"Total page count is {len(migrated)}, which is not divisible by 4 (saddle-stitch / signature binding standard).",
                recommendation="Add or trim pages (e.g. a Notes or Answer Key page) so total pages is a multiple of 4.",
            )
        )

    # Check primary theme foreground vs white/surface contrast
    primary_ratio = compute_contrast_ratio(theme["primary_color"], "#FFFFFF")
    if primary_ratio is not None and primary_ratio < WCAG_AA_LARGE:
        book_issues.append(
            QAIssue(
                severity="warning",
                code="THEME_LOW_CONTRAST",
                category="contrast",
                message=f"Theme primary color {theme['primary_color']} on white has contrast {primary_ratio}:1 (< {WCAG_AA_LARGE}:1 WCAG AA large text).",
                recommendation="Darken the primary theme color for better print and screen legibility.",
            )
        )

    book_issues.extend(_check_toc_consistency(migrated))

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = launch_playwright_browser(pw)
        try:
            pw_page = browser.new_page(viewport={"width": 900, "height": 1200})
            for page in migrated:
                p_issues: List[QAIssue] = []
                metrics = _inspect_page_in_playwright(pw_page, book, page, migrated, project_dir)

                # 1. Text overflow/clipping & safe area
                if metrics["overflow"]:
                    p_issues.append(
                        QAIssue(
                            severity="error",
                            code="TEXT_OVERFLOW",
                            category="overflow",
                            page_number=page.page_number,
                            page_id=page.page_id,
                            message=f"Page {page.page_number} content overflows or clips beyond the page boundary.",
                            recommendation="Click 'Fix Automatically' to tighten spacing, scale font, shorten text, or split page.",
                            auto_fixable=True,
                        )
                    )
                if metrics["outsideSafeArea"]:
                    p_issues.append(
                        QAIssue(
                            severity="error",
                            code="OUTSIDE_SAFE_AREA",
                            category="safe_area",
                            page_number=page.page_number,
                            page_id=page.page_id,
                            message=f"Page {page.page_number} has content extending outside the print safe-area margins.",
                            recommendation="Click 'Fix Automatically' or reduce block sizes so all elements stay inside margins.",
                            auto_fixable=True,
                        )
                    )

                # 2. Minimum font size
                if page.page_type not in (PageType.COVER, PageType.BACK_COVER):
                    if metrics.get("minFontPt") is not None and metrics["minFontPt"] + 0.2 < grade_min_pt:
                        p_issues.append(
                            QAIssue(
                                severity="error",
                                code="FONT_BELOW_GRADE_MIN",
                                category="typography",
                                page_number=page.page_number,
                                page_id=page.page_id,
                                message=f"Page {page.page_number} minimum font size is {metrics['minFontPt']}pt (grade minimum is {grade_min_pt}pt).",
                                recommendation=f"Increase body font size to at least {grade_min_pt}pt.",
                                auto_fixable=True,
                            )
                        )

                # 3. Color contrast (WCAG AA)
                seen_contrast = False
                for c in metrics.get("contrasts", []):
                    ratio = compute_contrast_ratio(c["fg"], c["bg"])
                    if ratio is None:
                        continue
                    is_large = c["pt"] >= 18.0 or (c["bold"] and c["pt"] >= 14.0)
                    threshold = WCAG_AA_LARGE if is_large else WCAG_AA_NORMAL
                    if ratio < threshold and not seen_contrast:
                        seen_contrast = True
                        p_issues.append(
                            QAIssue(
                                severity="warning",
                                code="LOW_COLOR_CONTRAST",
                                category="contrast",
                                page_number=page.page_number,
                                page_id=page.page_id,
                                message=f"Page {page.page_number} has low contrast ({ratio}:1 < {threshold}:1 WCAG AA) on '{c['sample']}'.",
                                recommendation="Use darker text or a higher-contrast surface color.",
                            )
                        )

                # 4. Stranded headings & widows/orphans
                if metrics.get("strandedHeading"):
                    p_issues.append(
                        QAIssue(
                            severity="warning",
                            code="STRANDED_HEADING",
                            category="pagination",
                            page_number=page.page_number,
                            page_id=page.page_id,
                            message=f"Heading '{metrics['strandedHeading']}' appears stranded at the bottom of page {page.page_number}.",
                            recommendation="Move the heading with its following block or adjust spacing.",
                            auto_fixable=True,
                        )
                    )
                if metrics.get("widowOrphanSuspects", 0) > 0:
                    p_issues.append(
                        QAIssue(
                            severity="warning",
                            code="WIDOW_ORPHAN_RISK",
                            category="pagination",
                            page_number=page.page_number,
                            page_id=page.page_id,
                            message=f"Page {page.page_number} has paragraph(s) without sufficient orphan/widow protection.",
                            recommendation="Ensure CSS orphans/widows >= 3 is applied.",
                        )
                    )

                # 5. Image resolution vs print size (< 300 DPI)
                for img in metrics.get("images", []):
                    src = img.get("src") or ""
                    local_path = _resolve_local_image_path(src, project_dir)
                    if local_path and local_path.suffix.lower() == ".svg":
                        continue
                    if src.startswith("data:image/svg+xml"):
                        continue
                    nat_w = img.get("naturalWidth", 0)
                    nat_h = img.get("naturalHeight", 0)
                    if local_path and (nat_w == 0 or nat_h == 0):
                        try:
                            with Image.open(local_path) as im:
                                nat_w, nat_h = im.size
                        except Exception:
                            pass
                    rw = img.get("renderedWidthIn", 0) or 0
                    rh = img.get("renderedHeightIn", 0) or 0
                    if nat_w > 0 and nat_h > 0 and rw > 0.1 and rh > 0.1:
                        dpi_x = nat_w / rw
                        dpi_y = nat_h / rh
                        eff_dpi = math.floor(min(dpi_x, dpi_y))
                        if eff_dpi < MIN_PRINT_DPI:
                            p_issues.append(
                                QAIssue(
                                    severity="warning",
                                    code="LOW_IMAGE_DPI",
                                    category="image_dpi",
                                    page_number=page.page_number,
                                    page_id=page.page_id,
                                    message=f"Image on page {page.page_number} is {eff_dpi} DPI at print size ({nat_w}x{nat_h}px), below 300 DPI.",
                                    recommendation="Replace with a higher-resolution raster image or SVG illustration.",
                                )
                            )

                # 6. Empty / near-empty pages (skip block-based check for structured script books rendered via storybook_renderer)
                is_structured_script = "BOOK PAGE " in (getattr(book, "script_text", "") or "").upper()
                if not is_structured_script and page.page_type not in (PageType.COVER, PageType.BACK_COVER):
                    if len(page.blocks) == 0 or (metrics.get("bodyTextLen", 0) < 25 and not metrics.get("images")):
                        p_issues.append(
                            QAIssue(
                                severity="error",
                                code="EMPTY_OR_NEAR_EMPTY_PAGE",
                                category="empty_page",
                                page_number=page.page_number,
                                page_id=page.page_id,
                                message=f"Page {page.page_number} is empty or near-empty.",
                                recommendation="Add content blocks or regenerate this page.",
                                auto_fixable=True,
                            )
                        )
                    elif metrics["usedRatio"] < 0.65:
                        p_issues.append(
                            QAIssue(
                                severity="warning",
                                code="UNDERFILLED_PAGE",
                                category="empty_page",
                                page_number=page.page_number,
                                page_id=page.page_id,
                                message=f"Page {page.page_number} has >35% blank space ({metrics['usedRatio']:.0%} filled).",
                                recommendation="Click 'Fix Automatically' to enlarge illustrations or expand spacing.",
                                auto_fixable=True,
                            )
                        )

                page_summaries.append(
                    PageQASummary(
                        page_id=page.page_id,
                        page_number=page.page_number,
                        title=page.title or f"Page {page.page_number}",
                        page_type=page.page_type.value,
                        overflow=bool(metrics["overflow"]),
                        used_ratio=float(metrics["usedRatio"]),
                        issues=p_issues,
                    )
                )
        finally:
            browser.close()

    all_issues = list(book_issues) + [iss for ps in page_summaries for iss in ps.issues]
    error_count = sum(1 for i in all_issues if i.severity == "error")
    warning_count = sum(1 for i in all_issues if i.severity == "warning")

    return PreflightReport(
        book_id=book.book_id,
        passed=(error_count == 0),
        total_pages=len(migrated),
        error_count=error_count,
        warning_count=warning_count,
        book_issues=book_issues,
        pages=page_summaries,
    )
