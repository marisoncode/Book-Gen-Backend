from __future__ import annotations

from difflib import SequenceMatcher
from typing import List
from app.schemas.book import (
    BookProject,
    PageData,
    PageType,
    ValidationIssue,
    ValidationReport,
)
from app.services.storage.base import ProjectStorage


def validate_book_project(
    storage: ProjectStorage,
    book: BookProject,
    bridge_available: bool = False,
) -> ValidationReport:
    pages = storage.list_pages(book.book_id)
    project_dir = storage.get_project_dir(book.book_id)

    passed_checks: List[str] = []
    warnings: List[ValidationIssue] = []
    critical_errors: List[ValidationIssue] = []

    if not pages:
        critical_errors.append(
            ValidationIssue(
                severity="critical",
                category="content",
                code="NO_PAGES",
                message="Book has no generated pages.",
                recommendation="Run Book Generation before validating or exporting.",
            )
        )
        return ValidationReport(
            book_id=book.book_id,
            passed=False,
            passed_checks=passed_checks,
            warnings=warnings,
            critical_errors=critical_errors,
        )

    passed_checks.append(f"Book contains {len(pages)} structured page(s).")

    # Check page numbering sequence
    expected_nums = list(range(1, len(pages) + 1))
    actual_nums = [p.page_number for p in pages]
    if actual_nums == expected_nums:
        passed_checks.append("Page numbering sequence (1..N) is contiguous and valid.")
    else:
        critical_errors.append(
            ValidationIssue(
                severity="critical",
                category="export",
                code="PAGE_ORDER_INVALID",
                message=f"Page numbers {actual_nums} do not match expected {expected_nums}.",
                recommendation="Reorder or renumber pages before export.",
            )
        )

    seen_questions: set[str] = set()
    svg_ok = True

    for page in pages:
        # 1. Title check
        if not page.title.strip():
            warnings.append(
                ValidationIssue(
                    severity="warning",
                    category="content",
                    page_number=page.page_number,
                    page_id=page.page_id,
                    code="MISSING_TITLE",
                    message=f"Page {page.page_number} has no title.",
                    recommendation="Add a descriptive title for artboard and TOC clarity.",
                )
            )

        # 2. Empty page check
        visible_els = [e for e in page.elements if e.visible]
        if len(visible_els) <= 1:
            critical_errors.append(
                ValidationIssue(
                    severity="critical",
                    category="layout",
                    page_number=page.page_number,
                    page_id=page.page_id,
                    code="EMPTY_PAGE",
                    message=f"Page {page.page_number} appears empty.",
                    recommendation="Add content or regenerate this page.",
                )
            )

        # 3. Layout boundary & font-size checks
        w_mm = page.dimensions.width_mm
        h_mm = page.dimensions.height_mm
        for el in visible_els:
            if el.x_mm < -0.5 or el.y_mm < -0.5 or (el.x_mm + el.width_mm) > w_mm + 0.5 or (el.y_mm + el.height_mm) > h_mm + 0.5:
                warnings.append(
                    ValidationIssue(
                        severity="warning",
                        category="layout",
                        page_number=page.page_number,
                        page_id=page.page_id,
                        element_id=el.element_id,
                        code="OUT_OF_BOUNDS",
                        message=f"Element {el.element_id} extends beyond A4 page boundary.",
                        recommendation="Move or resize element inside page boundaries.",
                    )
                )
            if el.style.font_size is not None and el.style.font_size < 7.0:
                warnings.append(
                    ValidationIssue(
                        severity="warning",
                        category="layout",
                        page_number=page.page_number,
                        page_id=page.page_id,
                        element_id=el.element_id,
                        code="SMALL_FONT",
                        message=f"Element {el.element_id} uses small font ({el.style.font_size}pt).",
                        recommendation="Increase font size to at least 8pt for readability.",
                    )
                )
            if el.asset_path:
                asset_file = project_dir / el.asset_path
                if not asset_file.exists():
                    critical_errors.append(
                        ValidationIssue(
                            severity="critical",
                            category="export",
                            page_number=page.page_number,
                            page_id=page.page_id,
                            element_id=el.element_id,
                            code="MISSING_ASSET",
                            message=f"Referenced asset {el.asset_path} does not exist.",
                            recommendation="Regenerate or replace the missing asset.",
                        )
                    )

        # 4. Duplicate MCQ check & answer key check
        if page.page_type in (PageType.MCQ, PageType.QUIZ):
            for q in page.content_data.get("questions", []):
                q_text = str(q.get("question", "")).strip().lower()
                if q_text in seen_questions:
                    warnings.append(
                        ValidationIssue(
                            severity="warning",
                            category="content",
                            page_number=page.page_number,
                            page_id=page.page_id,
                            code="DUPLICATE_QUESTION",
                            message=f"Duplicate question detected on page {page.page_number}.",
                            recommendation="Edit or regenerate question for variety.",
                        )
                    )
                seen_questions.add(q_text)
                opts = q.get("options", [])
                c_idx = q.get("correct_index", -1)
                if not isinstance(c_idx, int) or c_idx < 0 or c_idx >= len(opts):
                    critical_errors.append(
                        ValidationIssue(
                            severity="critical",
                            category="content",
                            page_number=page.page_number,
                            page_id=page.page_id,
                            code="INVALID_ANSWER_KEY",
                            message=f"Question on page {page.page_number} has an invalid correct_index.",
                            recommendation="Fix correct_index in question data.",
                        )
                    )

        # 4b. Content density / border safe-area overflow risk check
        if page.page_type not in (PageType.COVER, PageType.TABLE_OF_CONTENTS, PageType.BACK_COVER):
            paras = [str(p) for p in (page.content_data or {}).get("paragraphs", [])]
            word_cnt = sum(len(x.split()) for x in paras)
            if word_cnt > 360:
                warnings.append(
                    ValidationIssue(
                        severity="warning",
                        category="layout",
                        page_number=page.page_number,
                        page_id=page.page_id,
                        code="CONTENT_OVERFLOW_RISK",
                        message=f"Page {page.page_number} has {word_cnt} words, risking A4 boundary or footer overflow.",
                        recommendation="Split overflowing content into a continuation page or switch to text_focus layout.",
                    )
                )

        # 5. SVG existence check
        svg_file = project_dir / "svg" / f"{page.page_id}.svg"
        if not svg_file.exists():
            svg_ok = False
            critical_errors.append(
                ValidationIssue(
                    severity="critical",
                    category="export",
                    page_number=page.page_number,
                    page_id=page.page_id,
                    code="MISSING_SVG",
                    message=f"Rendered SVG missing for page {page.page_number}.",
                    recommendation="Re-render the book SVGs before export.",
                )
            )

    if svg_ok:
        passed_checks.append("All pages have rendered A4 SVG files.")

    # 6. Content-aware checks: title vs content, TOC exclusions, duplicate pages, stale PDF
    cover_pages = [p for p in pages if p.page_type == PageType.COVER]
    if len(cover_pages) > 1:
        critical_errors.append(
            ValidationIssue(
                severity="critical",
                category="content",
                code="MULTIPLE_COVERS",
                message=f"Expected 1 cover page, found {len(cover_pages)}.",
                recommendation="Keep only a single cover page.",
            )
        )

    page_texts: List[tuple[PageData, str]] = []
    for p in pages:
        t_low = (p.title or "").lower()
        body_parts = [str(p.content_data.get("body", "")), " ".join(str(x) for x in p.content_data.get("paragraphs", []))]
        body_low = " ".join(body_parts).lower()
        if "copyright" in t_low and ("welcome" in body_low or "learning objective" in body_low):
            critical_errors.append(
                ValidationIssue(
                    severity="critical",
                    category="content",
                    page_number=p.page_number,
                    page_id=p.page_id,
                    code="TITLE_CONTENT_MISMATCH",
                    message=f"Page {p.page_number} ('{p.title}') contains welcome/learning-objective text instead of copyright notice.",
                    recommendation="Replace with proper copyright text or fix page_type.",
                )
            )
        if p.page_type == PageType.TABLE_OF_CONTENTS:
            for ent in p.content_data.get("entries", []):
                ent_title = str(ent.get("title", "") if isinstance(ent, dict) else ent).lower()
                if any(bad in ent_title for bad in ("cover", "copyright", "table of contents", "back cover")):
                    warnings.append(
                        ValidationIssue(
                            severity="warning",
                            category="content",
                            page_number=p.page_number,
                            page_id=p.page_id,
                            code="TOC_INVALID_ENTRY",
                            message=f"TOC on page {p.page_number} lists excluded front/back matter: '{ent_title}'.",
                            recommendation="Exclude cover, copyright, TOC, and back cover from TOC.",
                        )
                    )
        norm = " ".join(body_low.split())
        if len(norm) >= 30:
            for prev_p, prev_txt in page_texts:
                if SequenceMatcher(None, prev_txt, norm).ratio() >= 0.85:
                    warnings.append(
                        ValidationIssue(
                            severity="warning",
                            category="content",
                            page_number=p.page_number,
                            page_id=p.page_id,
                            code="DUPLICATE_PAGE_CONTENT",
                            message=f"Page {p.page_number} is near-duplicate of page {prev_p.page_number}.",
                            recommendation="Regenerate or differentiate duplicate page content.",
                        )
                    )
                    break
            page_texts.append((p, norm))

    for pdf_cand in (project_dir / "exports" / "book.pdf", project_dir / "book.pdf"):
        if pdf_cand.exists():
            try:
                from pypdf import PdfReader
                reader = PdfReader(str(pdf_cand))
                pdf_count = len(reader.pages)
                if pdf_count != len(pages):
                    warnings.append(
                        ValidationIssue(
                            severity="warning",
                            category="export",
                            code="STALE_PDF_EXPORT",
                            message=f"Exported PDF has {pdf_count} pages, but book has {len(pages)} pages.",
                            recommendation="Re-export the PDF so it matches the current book.",
                        )
                    )
                if pdf_count >= 1 and len(pages) >= 2:
                    p1_text = (reader.pages[0].extract_text() or "").lower()
                    next_title = (pages[1].title or "").strip().lower()
                    if next_title and len(next_title) >= 4 and next_title in p1_text:
                        critical_errors.append(
                            ValidationIssue(
                                severity="critical",
                                category="layout",
                                page_number=1,
                                code="COVER_NOT_ISOLATED",
                                message=f"Cover page shares PDF page 1 with '{pages[1].title}'.",
                                recommendation="Ensure cover page has a forced page break before page 2.",
                            )
                        )
            except Exception:
                pass
            break

    if not (getattr(book.config, "grade", "") or "").strip() or not (getattr(book.config, "subject", "") or "").strip():
        warnings.append(
            ValidationIssue(
                severity="warning",
                category="content",
                code="MISSING_GRADE_OR_SUBJECT",
                message="Book grade or subject metadata is missing.",
                recommendation="Select both a Grade (1–12) and Subject for accurate cover branding and curriculum alignment.",
            )
        )
    else:
        passed_checks.append(f"Book grade ({book.config.grade}) and subject ({book.config.subject}) configured.")

    logo_cfg = getattr(book.config, "logo", None)
    if logo_cfg is None or not getattr(logo_cfg, "enabled", True):
        warnings.append(
            ValidationIssue(
                severity="warning",
                category="layout",
                code="LOGO_DISABLED",
                message="Mandatory Academy Logo is disabled.",
                recommendation="Enable the Academy Logo for consistent educational branding.",
            )
        )
    else:
        passed_checks.append(f"Academy Logo configured ({getattr(logo_cfg, 'mode', 'auto')} mode).")

    if book.analysis and getattr(book.analysis, "validation_flags", None):
        for flag_msg in book.analysis.validation_flags:
            warnings.append(
                ValidationIssue(
                    severity="warning",
                    category="content",
                    code="SOURCE_CONTENT_FLAG",
                    message=str(flag_msg),
                    recommendation="Review flagged source content directly; original text was preserved unaltered.",
                )
            )

    if not bridge_available:
        warnings.append(
            ValidationIssue(
                severity="warning",
                category="export",
                code="BRIDGE_OFFLINE",
                message="Local Adobe Illustrator bridge is not currently running.",
                recommendation="Start illustrator-bridge/bridge.py for native .ai export, or download the SVG package.",
            )
        )
    else:
        passed_checks.append("Adobe Illustrator local bridge is online and ready.")

    report = ValidationReport(
        book_id=book.book_id,
        passed=len(critical_errors) == 0,
        passed_checks=passed_checks,
        warnings=warnings,
        critical_errors=critical_errors,
    )
    storage.save_validation_report(report)
    return report
