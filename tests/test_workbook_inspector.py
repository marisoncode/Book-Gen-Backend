"""Tests for the Automated Workbook Quality Checker (real PDF inspection via pypdf + Pillow)."""
from __future__ import annotations

from pathlib import Path

from pypdf import PdfWriter

from app.services.qa.workbook_inspector import inspect_workbook_pdf


def test_missing_pdf_fails_critically(tmp_path: Path):
    report = inspect_workbook_pdf("book_test", tmp_path / "missing.pdf", expected_fonts=["Poppins"])
    assert report.approved is False
    assert report.critical_count == 1
    assert report.overall_score == 0.0
    assert report.status == "Poor"


def test_blank_a4_pdf_detected_and_not_approved(tmp_path: Path):
    pdf_path = tmp_path / "blank_a4.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=595.28, height=841.89)
    with pdf_path.open("wb") as f:
        writer.write(f)

    report = inspect_workbook_pdf("book_blank", pdf_path, expected_fonts=["Poppins"])
    assert report.total_pages == 1
    assert report.critical_count >= 1
    assert report.approved is False
    assert sum(c.weight for c in report.categories) == 100
    assert any(i.code == "blank_page" for i in report.page_issues.get("1", []))
