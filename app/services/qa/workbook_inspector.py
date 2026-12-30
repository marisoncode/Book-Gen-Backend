"""Automated Workbook Quality Checker inspecting the ACTUAL rendered PDF.

Uses pypdf + Pillow (zero pymupdf dependency so it runs cleanly on Windows).
Produces real weighted scores (Typography 20, Image quality 20, Page layout 20,
Educational correctness 25, PDF technical quality 15) with critical-failure overrides.
"""
from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Set

from PIL import Image
from pydantic import BaseModel, Field
from pypdf import PdfReader

from app.services.content.garbled_detector import detect_garbled_spans

A4_W_PT = 595.28
A4_H_PT = 841.89
PT_TOL = 20.0


class QualityIssue(BaseModel):
    severity: Literal["critical", "warning", "passed"]
    category: Literal["typography", "image_quality", "layout", "educational", "technical"]
    page_number: int
    code: str
    message: str
    recommendation: str = ""


class CategoryScore(BaseModel):
    category: str
    weight: int
    score: float
    passed: int = 0
    warnings: int = 0
    critical: int = 0


class WorkbookQualityReport(BaseModel):
    book_id: str
    pdf_path: str
    overall_score: float
    status: Literal["Excellent", "Good", "Needs improvement", "Poor"]
    approved: bool
    total_pages: int
    passed_checks: int
    warnings_count: int
    critical_count: int
    categories: List[CategoryScore] = Field(default_factory=list)
    page_issues: Dict[str, List[QualityIssue]] = Field(default_factory=dict)
    summary: str = ""
    recommendations: List[str] = Field(default_factory=list)


def _status_from_score(score: float) -> Literal["Excellent", "Good", "Needs improvement", "Poor"]:
    if score >= 90:
        return "Excellent"
    if score >= 80:
        return "Good"
    if score >= 70:
        return "Needs improvement"
    return "Poor"


def _extract_page_fonts(page: Any) -> List[str]:
    fonts: List[str] = []
    try:
        resources = page.get("/Resources")
        if resources and "/Font" in resources:
            font_dict = resources["/Font"].get_object()
            for _, ref in font_dict.items():
                fobj = ref.get_object()
                bf = str(fobj.get("/BaseFont", "")).lstrip("/")
                if bf and bf not in fonts:
                    fonts.append(bf)
    except Exception:
        pass
    return fonts


def inspect_workbook_pdf(
    book_id: str,
    pdf_path: Path,
    expected_fonts: Optional[List[str]] = None,
) -> WorkbookQualityReport:
    """Inspect an actual rendered PDF file on disk and return a structured quality report."""
    page_issues: Dict[str, List[QualityIssue]] = {}
    recommendations: List[str] = []

    def _add(issue: QualityIssue) -> None:
        key = str(issue.page_number)
        page_issues.setdefault(key, []).append(issue)

    if not pdf_path.exists() or pdf_path.stat().st_size == 0:
        _add(
            QualityIssue(
                severity="critical",
                category="technical",
                page_number=0,
                code="pdf_missing_or_empty",
                message="Rendered PDF file is missing or empty.",
                recommendation="Regenerate the PDF before approving.",
            )
        )
        return WorkbookQualityReport(
            book_id=book_id,
            pdf_path=str(pdf_path),
            overall_score=0.0,
            status="Poor",
            approved=False,
            total_pages=0,
            passed_checks=0,
            warnings_count=0,
            critical_count=1,
            page_issues=page_issues,
            summary="Critical failure: PDF file is missing or empty.",
            recommendations=["Regenerate the PDF before approving."],
        )

    reader = PdfReader(str(pdf_path))
    total_pages = len(reader.pages)
    if total_pages == 0:
        _add(
            QualityIssue(
                severity="critical",
                category="technical",
                page_number=0,
                code="pdf_zero_pages",
                message="PDF contains 0 pages.",
                recommendation="Check book outline and HTML-to-PDF export.",
            )
        )

    expected_norm = [f.strip().lower().replace(" ", "") for f in (expected_fonts or []) if f.strip()]
    seen_texts: Set[str] = set()
    cat_deductions = {
        "typography": 0.0,
        "image_quality": 0.0,
        "layout": 0.0,
        "educational": 0.0,
        "technical": 0.0,
    }
    cat_weights = {
        "typography": 20,
        "image_quality": 20,
        "layout": 20,
        "educational": 25,
        "technical": 15,
    }

    for idx, page in enumerate(reader.pages, start=1):
        # 1. Technical / page dimensions (A4 check)
        w = float(page.mediabox.width)
        h = float(page.mediabox.height)
        if abs(w - A4_W_PT) > PT_TOL or abs(h - A4_H_PT) > PT_TOL:
            _add(
                QualityIssue(
                    severity="warning",
                    category="layout",
                    page_number=idx,
                    code="non_a4_dimensions",
                    message=f"Page size {w:.0f}×{h:.0f}pt deviates from A4 ({A4_W_PT:.0f}×{A4_H_PT:.0f}pt).",
                    recommendation="Verify @page A4 CSS dimensions during PDF export.",
                )
            )
            cat_deductions["layout"] += 3.0
        else:
            _add(
                QualityIssue(
                    severity="passed",
                    category="technical",
                    page_number=idx,
                    code="a4_dimensions_ok",
                    message="Page dimensions match A4 print format.",
                )
            )

        # 2. Extract text & check blank pages / duplicates / garbled Indic text
        try:
            text = (page.extract_text() or "").strip()
        except Exception:
            text = ""
            _add(
                QualityIssue(
                    severity="critical",
                    category="technical",
                    page_number=idx,
                    code="page_text_unreadable",
                    message="Failed to extract text from PDF page.",
                )
            )
            cat_deductions["technical"] += 8.0

        word_count = len(text.split())
        garbled = detect_garbled_spans(text)
        if garbled:
            _add(
                QualityIssue(
                    severity="warning",
                    category="educational",
                    page_number=idx,
                    code="garbled_indic_text",
                    message=f"Detected {len(garbled)} potentially corrupted Indic text span(s).",
                    recommendation="Restore corrupted Tamil/Devanagari characters and re-export.",
                )
            )
            cat_deductions["educational"] += 5.0

        if word_count > 15:
            norm_txt = " ".join(text.lower().split())[:200]
            if norm_txt in seen_texts:
                _add(
                    QualityIssue(
                        severity="warning",
                        category="educational",
                        page_number=idx,
                        code="repeated_page_content",
                        message="Page contains text repeated from an earlier page.",
                        recommendation="Review section splitting and remove duplicate content.",
                    )
                )
                cat_deductions["educational"] += 4.0
            else:
                seen_texts.add(norm_txt)

        # 3. Typography check (embedded PDF fonts)
        fonts = _extract_page_fonts(page)
        if expected_norm and fonts:
            fonts_norm = [f.lower().replace(" ", "").replace("-", "") for f in fonts]
            matched = any(exp in fn for exp in expected_norm for fn in fonts_norm)
            if not matched:
                _add(
                    QualityIssue(
                        severity="warning",
                        category="typography",
                        page_number=idx,
                        code="unexpected_font_substitution",
                        message=f"Expected {expected_fonts}, found {', '.join(fonts[:4])}.",
                        recommendation="Ensure selected fonts are loaded before PDF print.",
                    )
                )
                cat_deductions["typography"] += 2.5
            else:
                _add(
                    QualityIssue(
                        severity="passed",
                        category="typography",
                        page_number=idx,
                        code="font_match_ok",
                        message="Expected font family detected in PDF.",
                    )
                )

        # 4. Embedded image resolution check
        img_count = 0
        min_dim = 1200 if idx == 1 else 512
        try:
            for img_file in getattr(page, "images", []):
                img_count += 1
                with Image.open(io.BytesIO(img_file.data)) as im:
                    iw, ih = im.size
                if iw < min_dim and ih < min_dim:
                    _add(
                        QualityIssue(
                            severity="warning",
                            category="image_quality",
                            page_number=idx,
                            code="low_resolution_image",
                            message=f"Embedded image is {iw}×{ih}px (recommended >= {min_dim}px).",
                            recommendation="Replace or regenerate with a higher-resolution illustration.",
                        )
                    )
                    cat_deductions["image_quality"] += 3.0
                else:
                    _add(
                        QualityIssue(
                            severity="passed",
                            category="image_quality",
                            page_number=idx,
                            code="image_resolution_ok",
                            message=f"Image resolution OK ({iw}×{ih}px).",
                        )
                    )
        except Exception:
            pass

        # 5. Unintended blank page check
        if word_count == 0 and img_count == 0:
            _add(
                QualityIssue(
                    severity="critical",
                    category="layout",
                    page_number=idx,
                    code="blank_page",
                    message="Page appears completely blank (no text and no images).",
                    recommendation="Remove empty page break or add content.",
                )
            )
            cat_deductions["layout"] += 8.0

    # Aggregate counts & category scores
    all_issues = [iss for lst in page_issues.values() for iss in lst]
    passed_cnt = sum(1 for i in all_issues if i.severity == "passed")
    warn_cnt = sum(1 for i in all_issues if i.severity == "warning")
    crit_cnt = sum(1 for i in all_issues if i.severity == "critical")

    categories: List[CategoryScore] = []
    total_score = 0.0
    for cat, weight in cat_weights.items():
        cat_score = round(max(0.0, weight - cat_deductions[cat]), 1)
        total_score += cat_score
        categories.append(
            CategoryScore(
                category=cat,
                weight=weight,
                score=cat_score,
                passed=sum(1 for i in all_issues if i.category == cat and i.severity == "passed"),
                warnings=sum(1 for i in all_issues if i.category == cat and i.severity == "warning"),
                critical=sum(1 for i in all_issues if i.category == cat and i.severity == "critical"),
            )
        )

    overall = round(min(100.0, max(0.0, total_score)), 1)
    status = _status_from_score(overall)
    # Critical failures ALWAYS prevent automatic approval regardless of score
    approved = (crit_cnt == 0) and (overall >= 70.0)

    seen_rec: Set[str] = set()
    for iss in all_issues:
        if iss.recommendation and iss.recommendation not in seen_rec:
            seen_rec.add(iss.recommendation)
            recommendations.append(iss.recommendation)

    summary = (
        f"Inspected {total_pages} PDF page(s): {passed_cnt} passed, "
        f"{warn_cnt} warning(s), {crit_cnt} critical error(s). "
        f"Score: {overall}/100 ({status})."
    )
    return WorkbookQualityReport(
        book_id=book_id,
        pdf_path=str(pdf_path),
        overall_score=overall,
        status=status,
        approved=approved,
        total_pages=total_pages,
        passed_checks=passed_cnt,
        warnings_count=warn_cnt,
        critical_count=crit_cnt,
        categories=categories,
        page_issues=page_issues,
        summary=summary,
        recommendations=recommendations,
    )


def save_quality_report(project_dir: Path, report: WorkbookQualityReport) -> Path:
    project_dir.mkdir(parents=True, exist_ok=True)
    path = project_dir / "quality_report.json"
    path.write_text(json.dumps(report.model_dump(), indent=2, ensure_ascii=False), encoding="utf-8")
    return path
