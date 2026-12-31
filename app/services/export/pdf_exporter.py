from __future__ import annotations

import gc
import os
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Optional

_CHROMIUM_LOCK = threading.Lock()

from reportlab.graphics import renderPDF
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from svglib.svglib import svg2rlg

from app.services.rendering.html_book_renderer import render_full_book_html
from app.services.storage.base import ProjectStorage


def find_chromium_binary() -> Optional[str]:
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    for path in candidates:
        if Path(path).exists():
            return path
    for name in ("google-chrome", "chromium", "chrome", "msedge"):
        found = shutil.which(name)
        if found:
            return found
    return None


def launch_playwright_browser(pw):
    """Launches Playwright Chromium with low-memory flags suitable for 512MB containers."""
    exe = find_chromium_binary()
    args = [
        "--disable-gpu",
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--disable-extensions",
        "--disable-background-networking",
        "--disable-default-apps",
        "--disable-sync",
        "--metrics-recording-only",
        "--no-first-run",
        "--renderer-process-limit=1",
        "--js-flags=--max-old-space-size=128",
    ]
    if os.getenv("RENDER") or os.getenv("LOW_MEMORY_MODE", "").lower() in ("1", "true", "yes"):
        args.append("--no-zygote")
    kwargs = {
        "headless": True,
        "args": args,
    }
    if exe:
        kwargs["executable_path"] = exe
    return pw.chromium.launch(**kwargs)


def find_ghostscript_binary() -> Optional[str]:
    for name in ("gswin64c", "gswin32c", "gs"):
        found = shutil.which(name)
        if found:
            return found
    gs_root = Path(r"C:\Program Files\gs")
    if gs_root.exists():
        for exe in sorted(gs_root.glob("*/bin/gswin64c.exe"), reverse=True):
            return str(exe)
    return None


def convert_pdf_to_cmyk_pdfx(src_pdf: Path, out_pdf: Path) -> Path:
    """Converts an RGB PDF to print-ready CMYK PDF/X using Ghostscript."""
    gs = find_ghostscript_binary()
    if not gs:
        raise RuntimeError(
            "Ghostscript binary (gswin64c / gs) not found. Install Ghostscript to enable CMYK/PDF-X export."
        )
    cmd = [
        gs,
        "-dPDFX",
        "-dBATCH",
        "-dNOPAUSE",
        "-dNOOUTERSAVE",
        "-sDEVICE=pdfwrite",
        "-sColorConversionStrategy=CMYK",
        "-dProcessColorModel=/DeviceCMYK",
        f"-sOutputFile={out_pdf}",
        str(src_pdf),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0 or not out_pdf.exists():
        raise RuntimeError(f"Ghostscript CMYK/PDF-X conversion failed: {res.stderr[:300]}")
    return out_pdf


def export_book_to_pdf(
    storage: ProjectStorage,
    book_id: str,
    bleed_mm: float = 0.0,
    crop_marks: bool = False,
    cmyk_pdfx: bool = False,
) -> Path:
    """
    Renders the book as HTML + CSS Grid/Flexbox and exports a true A4 PDF via
    Playwright Chromium (waiting for local @font-face fonts and images, with
    prefer_css_page_size=True). Supports optional 3mm bleed, crop marks, and
    Ghostscript CMYK/PDF-X conversion. Falls back to svglib + reportlab if unavailable.
    """
    book = storage.get_book(book_id)
    if not book:
        raise FileNotFoundError(f"Book {book_id} not found")

    pages = storage.list_pages(book_id)
    if not pages:
        raise ValueError("No generated pages available to export as PDF.")

    project_dir = storage.get_project_dir(book_id)
    exports_dir = project_dir / "exports"
    exports_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = exports_dir / "book.pdf"
    html_path = exports_dir / "book.html"

    if "BOOK PAGE " in (book.script_text or "").upper():
        from app.services.book.script_parser import parse_structured_50_page_script
        from app.services.design.design_settings import resolve_design_settings
        from app.services.rendering.storybook_renderer import render_script_book_html

        parsed = parse_structured_50_page_script(book.script_text)
        settings = resolve_design_settings(book, parsed)
        html_str = render_script_book_html(
            parsed,
            settings=settings,
            book=book,
        )
    else:
        html_str = render_full_book_html(
            book,
            pages,
            project_dir=project_dir,
            bleed_mm=bleed_mm,
            crop_marks=crop_marks,
        )
    html_path.write_text(html_str, encoding="utf-8")
    del html_str
    gc.collect()

    try:
        from playwright.sync_api import sync_playwright

        with _CHROMIUM_LOCK:
            with sync_playwright() as pw:
                browser = launch_playwright_browser(pw)
                try:
                    pg = browser.new_page()
                    pg.goto(html_path.resolve().as_uri(), wait_until="networkidle")
                    missing_fonts = pg.evaluate(
                        """async (fonts) => {
                            await document.fonts.ready;
                            const imgs = Array.from(document.images || []);
                            await Promise.all(imgs.map(img => img.complete ? Promise.resolve() : new Promise(res => {
                                img.addEventListener('load', res, { once: true });
                                img.addEventListener('error', res, { once: true });
                            })));
                            return fonts.filter(f => f && !document.fonts.check(`12px "${f}"`));
                        }""",
                        [getattr(book.config, "heading_font", None), getattr(book.config, "body_font", None)],
                    )
                    if missing_fonts:
                        import logging
                        logging.getLogger(__name__).warning(
                            "Web font(s) did not report loaded (%s); continuing Playwright PDF export with fallback sans font.",
                            ", ".join(missing_fonts),
                        )
                    pg.pdf(
                        path=str(pdf_path),
                        prefer_css_page_size=True,
                        print_background=True,
                    )
                finally:
                    browser.close()
                    gc.collect()

        if pdf_path.exists() and pdf_path.stat().st_size > 1000:
            if cmyk_pdfx:
                return convert_pdf_to_cmyk_pdfx(pdf_path, exports_dir / "book_cmyk_pdfx.pdf")
            return pdf_path
    except Exception as exc:
        import logging
        logging.getLogger(__name__).exception("Playwright PDF export failed, falling back to svglib/reportlab: %s", exc)

    # Fallback: svglib + reportlab
    w_pt = book.config.dimensions.width_mm * mm
    h_pt = book.config.dimensions.height_mm * mm
    c = canvas.Canvas(str(pdf_path), pagesize=(w_pt, h_pt))
    c.setTitle(book.config.title)
    c.setAuthor(book.config.author)

    for page in pages:
        svg_file = project_dir / "svg" / f"{page.page_id}.svg"
        if not svg_file.exists():
            continue
        drawing = svg2rlg(str(svg_file))
        if drawing is not None and drawing.width > 0 and drawing.height > 0:
            sx = w_pt / drawing.width
            sy = h_pt / drawing.height
            scale = min(sx, sy)
            drawing.scale(scale, scale)
            renderPDF.draw(drawing, c, 0, h_pt - drawing.height * scale)
        c.showPage()

    c.save()
    if cmyk_pdfx:
        return convert_pdf_to_cmyk_pdfx(pdf_path, exports_dir / "book_cmyk_pdfx.pdf")
    return pdf_path
