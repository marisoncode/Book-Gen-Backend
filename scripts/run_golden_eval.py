from __future__ import annotations

import asyncio
import json
from pathlib import Path
import sys
import tempfile
from typing import Any, Dict, List

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.schemas.book import BookConfig, BookProject, InputMode, PageType
from app.services.book.pipeline import run_full_book_generation
from app.services.jobs import job_manager
from app.services.qa.preflight import run_preflight_qa
from app.services.qa.vision_critic import _call_gemini_vision_sync
from app.services.rendering.html_book_renderer import render_page_html
from app.services.export.pdf_exporter import launch_playwright_browser
from app.services.storage.json_storage import LocalJsonProjectStorage

GOLDEN_DIR = BACKEND_DIR / "tests" / "golden"


def _compute_vision_score(book: BookProject, pages, project_dir: Path) -> str:
    if not settings.GEMINI_API_KEY.strip():
        return "N/A"
    from playwright.sync_api import sync_playwright

    scores: List[float] = []
    with sync_playwright() as pw:
        browser = launch_playwright_browser(pw)
        try:
            pw_page = browser.new_page(viewport={"width": 900, "height": 1200})
            for pg in pages[:3]:
                if pg.page_type in (PageType.COVER, PageType.BACK_COVER):
                    continue
                pw_page.set_content(render_page_html(book, pg, all_pages=pages, project_dir=project_dir), wait_until="load")
                verdict = _call_gemini_vision_sync(pw_page.screenshot(type="png"), book, pg)
                if isinstance(verdict, dict) and isinstance(verdict.get("scores"), dict):
                    vals = [float(v) for v in verdict["scores"].values() if isinstance(v, (int, float))]
                    if vals:
                        scores.append(sum(vals) / len(vals))
        finally:
            browser.close()
    return f"{sum(scores) / len(scores):.2f}" if scores else "N/A"


async def evaluate_golden_suite(golden_dir: Path = GOLDEN_DIR) -> List[Dict[str, Any]]:
    fixtures = sorted(golden_dir.glob("*.json"))
    results: List[Dict[str, Any]] = []

    with tempfile.TemporaryDirectory() as tmp:
        storage = LocalJsonProjectStorage(Path(tmp))
        for fp in fixtures:
            spec = json.loads(fp.read_text(encoding="utf-8"))
            book_id = spec["id"]
            cfg = BookConfig.model_validate(spec["config"])
            book = BookProject(
                book_id=book_id,
                config=cfg,
                input_mode=InputMode.SCRIPT,
                script_text=spec.get("script_text", ""),
            )
            storage.create_book(book)
            job = job_manager.create_job(book_id, "generate_book", "Golden eval")
            await run_full_book_generation(storage, book_id, job.job_id)

            refreshed_book = storage.get_book(book_id) or book
            pages = storage.list_pages(book_id)
            project_dir = storage.get_project_dir(book_id)
            qa_report = await asyncio.to_thread(run_preflight_qa, refreshed_book, pages, project_dir)
            vision_score = await asyncio.to_thread(_compute_vision_score, refreshed_book, pages, project_dir)

            overflow_count = sum(1 for p in qa_report.pages if p.overflow)
            content_pages = [
                p for p in qa_report.pages
                if p.page_type not in (PageType.COVER.value, PageType.BACK_COVER.value, PageType.TABLE_OF_CONTENTS.value)
            ]
            avg_blank = (
                sum(max(0.0, 1.0 - p.used_ratio) for p in content_pages) / len(content_pages)
                if content_pages
                else 0.0
            )
            results.append(
                {
                    "fixture": book_id,
                    "pages": qa_report.total_pages,
                    "overflow_count": overflow_count,
                    "blank_page_ratio": round(avg_blank, 3),
                    "qa_failures": qa_report.error_count,
                    "vision_score": vision_score,
                }
            )
    return results


def format_metrics_table(rows: List[Dict[str, Any]]) -> str:
    header = "| Fixture | Pages | Overflow Count | Blank-Page Ratio | QA Failures | Vision Score |"
    sep = "| --- | ---: | ---: | ---: | ---: | ---: |"
    lines = [header, sep]
    for r in rows:
        lines.append(
            f"| {r['fixture']} | {r['pages']} | {r['overflow_count']} | "
            f"{r['blank_page_ratio']:.1%} | {r['qa_failures']} | {r['vision_score']} |"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    rows = asyncio.run(evaluate_golden_suite())
    print(format_metrics_table(rows))
