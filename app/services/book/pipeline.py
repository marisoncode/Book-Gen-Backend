from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List

from app.schemas.book import (
    BookOutline,
    BookProject,
    BookStatus,
    OutlinePageSpec,
    PageData,
    PageType,
    SourceAnalysis,
)
from app.services.assets.asset_manager import create_or_reuse_illustration
from app.services.assets.svg_illustrations import build_diagram_svg, build_illustration_svg
from app.services.book.migration import migrate_page_to_blocks
from app.services.book.planner import analyze_book_source, generate_book_outline
from app.services.book.source_processor import load_all_source_texts
from app.services.content.generator import generate_page_content
from app.services.design.border_generator import ensure_book_border_file
from app.services.design.layout_engine import compose_page_layout
from app.services.jobs import job_manager
from app.services.rendering.page_fitter import fit_pages_with_playwright
from app.services.rendering.svg_renderer import render_page_to_svg
from app.services.storage.base import ProjectStorage
from app.services.storage.json_storage import atomic_write_text

logger = logging.getLogger(__name__)


async def run_full_book_generation(
    storage: ProjectStorage,
    book_id: str,
    job_id: str,
) -> None:
    """
    Runs the complete staged book-generation pipeline with real job progress updates:
    1. Analyze source (if needed)
    2. Plan outline (if needed)
    3. Generate page content & activities
    4. Generate visual assets & diagrams
    5. Compose page layouts
    6. Render A4 SVGs
    """
    try:
        book = storage.get_book(book_id)
        if not book:
            job_manager.update_job(job_id, status="failed", error="Book not found")
            return

        book.status = BookStatus.GENERATING
        storage.update_book(book)

        # Stage 1: Source Analysis
        job_manager.update_job(
            job_id,
            status="running",
            stage="analyzing_source",
            progress_percent=10,
            message="Analyzing source material and learning objectives...",
        )
        combined_source = load_all_source_texts(storage, book_id) or book.config.title

        if "BOOK PAGE " in combined_source.upper():
            from app.schemas.book import PageData
            from app.services.book.script_parser import parse_structured_50_page_script
            from app.services.assets.flux_image_service import build_flux_scene_prompt
            from app.services.design.config_loader import _load_yaml

            parsed = parse_structured_50_page_script(combined_source)
            book.config.title = parsed.title
            book.config.age_group = parsed.age_group
            bible_cfg = _load_yaml("character_bible.yaml")
            char_bible = bible_cfg.get("characters", {})
            style_prefix = bible_cfg.get("global_style_prefix", "")

            total_p = max(1, len(parsed.pages))
            for idx, sp in enumerate(parsed.pages, start=1):
                job_manager.update_job(
                    job_id,
                    status="running",
                    stage="generating_pages",
                    progress_percent=15 + int(75 * idx / total_p),
                    message=f"Building page {sp.number} of {total_p}...",
                )
                pt = PageType.COVER if sp.number == 1 else (PageType.BACK_COVER if sp.number == total_p else (PageType.STORY if sp.story_no else PageType.EXPLANATION))
                asset = None
                # Cloudflare image generation temporarily disabled; text-only book layout
                # if sp.illustration_brief and book.config.image_provider != "none":
                #     prompt = build_flux_scene_prompt(...)
                #     asset = await create_or_reuse_illustration(...)

                page_data = PageData(
                    page_id=f"page_{sp.number:03d}",
                    book_id=book_id,
                    page_number=sp.number,
                    page_type=pt,
                    title=sp.story_title or sp.heading or sp.section,
                    content={
                        "paragraphs": sp.text_blocks,
                        "moral": sp.learning_point,
                        "text_position": sp.layout.text_position,
                        "full_bleed": sp.layout.full_bleed,
                        "title_banner": sp.layout.title_banner,
                        "asset_id": asset.asset_id if asset else "",
                        "asset_path": getattr(asset, "path", "") if asset else "",
                    },
                )
                storage.save_page(page_data)

            book.status = BookStatus.READY
            storage.update_book(book)
            job_manager.update_job(
                job_id,
                status="completed",
                stage="completed",
                progress_percent=100,
                message=f"Generated {len(parsed.pages)} pages from structured script.",
            )
            return

        analysis = book.analysis
        if not analysis:
            analysis = await analyze_book_source(book, combined_source)
            book.analysis = analysis
            storage.update_book(book)

        # Stage 2: Outline Planning
        job_manager.update_job(
            job_id,
            stage="planning_book",
            progress_percent=22,
            message="Planning page-by-page book structure...",
        )
        outline = storage.get_outline(book_id)
        if not outline:
            outline = await generate_book_outline(book, analysis)
            storage.save_outline(outline)
        # Build and persist presentation-neutral blueprint.json + content_decisions.json
        try:
            from app.services.content.blueprint_planner import (
                build_blueprint,
                save_blueprint_and_decisions,
            )

            bp = build_blueprint(
                script_text=book.script_text or book.prompt_text or "",
                title=book.config.title,
                subject=book.config.subject,
                grade=book.config.grade,
                profile_override=getattr(book.config, "profile_override", None),
            )
            save_blueprint_and_decisions(project_dir, bp)
        except Exception as bp_exc:
            logger.warning("Blueprint generation skipped for %s: %s", book_id, bp_exc)

        total_pages = len(outline.pages)
        generated_contents: List[Dict[str, Any]] = []
        generated_pages: List[PageData] = []
        project_dir = storage.get_project_dir(book_id)
        ensure_book_border_file(project_dir, book)

        # Stage 3-6: Concurrent page generation (content -> assets) then layout -> SVG
        sem = asyncio.Semaphore(4)
        completed_count = 0
        page_results: Dict[int, tuple[Dict[str, Any], Any, Any]] = {}

        async def _build_page_assets(idx: int, spec: OutlinePageSpec, prev_contents: List[Dict[str, Any]]) -> None:
            nonlocal completed_count
            async with sem:
                content_data = await generate_page_content(
                    book,
                    analysis,
                    spec,
                    previous_pages_content=prev_contents,
                    source_text=combined_source,
                )
                asset = None
                svg_markup = None
                if book.config.image_provider != "none":
                    if spec.requires_diagram or spec.page_type in (
                        PageType.SCIENTIFIC_DIAGRAM,
                        PageType.PROCESS_DIAGRAM,
                    ):
                        diag = content_data.get("diagram")
                        has_real_items = isinstance(diag, dict) and any(
                            isinstance(b, dict) and len(b.get("items") or []) > 0
                            for b in (diag.get("branches") or [])
                        )
                        if has_real_items:
                            asset = await create_or_reuse_illustration(
                                storage,
                                book,
                                kind="diagram",
                                prompt=f"diagram:{spec.title}",
                                asset_type="diagram",
                                diagram_data=diag,
                            )
                            svg_markup = build_diagram_svg(
                                diag,
                                primary_color=book.config.primary_color,
                                secondary_color=book.config.secondary_color,
                            )
                    else:
                        custom_html_str = str(content_data.get("custom_html") or "")
                        ai_visual_type = str(content_data.get("visual_type") or "").strip().lower()
                        wants_scene_img = (
                            spec.page_type in (PageType.COVER, PageType.STORY, PageType.INTRODUCTION, PageType.COLORING)
                            or "[[image]]" in custom_html_str
                            or ai_visual_type == "scene_illustration"
                            or (spec.requires_illustration and not custom_html_str)
                        )
                        if wants_scene_img:
                            ill_kind = str(
                                content_data.get("coloring_kind")
                                or content_data.get("illustration_kind")
                                or ("cover" if spec.page_type == PageType.COVER else "interior_scene")
                            )
                            custom_brief = (content_data.get("illustration_prompt") or "").strip()
                            # Never pass Unit/Grade/Scene/Chapter titles into FLUX — they trigger fake text banners!
                            scene_hint = (
                                custom_brief
                                or getattr(spec, "content_description", "")
                                or f"friendly children exploring {book.config.subject}"
                            ).strip()[:260]
                            rich_prompt = f"{scene_hint}. {book.config.illustration_style}".strip(". ")
                            asset = await create_or_reuse_illustration(
                                storage,
                                book,
                                kind=ill_kind,
                                prompt=rich_prompt or f"{spec.page_type.value}:{ill_kind}",
                                asset_type="illustration",
                            )
                            if asset.mime_type == "image/svg+xml":
                                svg_file = project_dir / asset.relative_path
                                if svg_file.exists():
                                    svg_markup = svg_file.read_text(encoding="utf-8")

                page_results[idx] = (content_data, asset, svg_markup)
                completed_count += 1
                pct = 25 + int((completed_count / max(1, total_pages)) * 65)
                job_manager.update_job(
                    job_id,
                    stage="generating_pages",
                    progress_percent=pct,
                    message=f"Designed {completed_count} of {total_pages} pages...",
                )

        # Phase A: Generate all independent pages concurrently
        primary_tasks = [
            _build_page_assets(idx, spec, [])
            for idx, spec in enumerate(outline.pages)
            if spec.page_type not in (PageType.REVISION, PageType.ANSWER_KEY)
        ]
        if primary_tasks:
            await asyncio.gather(*primary_tasks)

        generated_contents = [
            page_results[idx][0]
            for idx, spec in enumerate(outline.pages)
            if idx in page_results
        ]

        # Phase B: Generate Revision & Answer Key pages using collected quiz/matching contents
        summary_tasks = [
            _build_page_assets(idx, spec, generated_contents)
            for idx, spec in enumerate(outline.pages)
            if spec.page_type in (PageType.REVISION, PageType.ANSWER_KEY)
        ]
        if summary_tasks:
            await asyncio.gather(*summary_tasks)

        # Compose, save, and render SVGs in exact page order
        for idx, spec in enumerate(outline.pages):
            content_data, asset, svg_markup = page_results[idx]
            page = compose_page_layout(
                book,
                spec,
                content_data,
                asset=asset,
                svg_markup=svg_markup,
            )
            page = migrate_page_to_blocks(page)
            storage.save_page(page)
            generated_pages.append(page)

            svg_text = render_page_to_svg(page, project_dir=project_dir)
            svg_path = project_dir / "svg" / f"{page.page_id}.svg"
            atomic_write_text(svg_path, svg_text, backup=False)

        # Measure & auto-fit pages in Playwright Chromium (skip on low-memory Render containers to avoid 512MB OOM)
        import gc
        import os

        skip_fitter = (
            os.getenv("DISABLE_PAGE_FITTER", "").lower() in ("1", "true", "yes")
            or bool(os.getenv("RENDER"))
        )
        if skip_fitter:
            logger.info("Skipping Playwright page fitter for %s (low-memory container mode)", book_id)
        else:
            try:
                job_manager.update_job(
                    job_id,
                    stage="fitting_pages",
                    progress_percent=92,
                    message="Measuring page layout and auto-fitting spacing...",
                )
                fitted_pages, fit_logs = await asyncio.to_thread(
                    fit_pages_with_playwright, book, generated_pages, project_dir
                )
                if fit_logs:
                    logger.info("Page fitter applied %d adjustments for %s", len(fit_logs), book_id)
                for p in fitted_pages:
                    storage.save_page(p)
                generated_pages = fitted_pages
            except Exception as fit_exc:
                logger.warning("Playwright page fitter skipped for %s: %s", book_id, fit_exc)
        gc.collect()

        # Update TOC if present
        _refresh_toc_if_present(storage, book, generated_pages, project_dir)

        book.page_ids = [p.page_id for p in generated_pages]
        book.status = BookStatus.READY
        storage.update_book(book)
        if hasattr(storage, "sync_project_files"):
            try:
                storage.sync_project_files(book_id)
            except Exception as sync_exc:
                logger.warning("GridFS asset sync skipped for %s: %s", book_id, sync_exc)

        job_manager.update_job(
            job_id,
            status="completed",
            stage="completed",
            progress_percent=100,
            message=f"Generated {len(generated_pages)} structured pages and A4 SVGs.",
            result={"page_count": len(generated_pages), "page_ids": book.page_ids},
        )
    except Exception as exc:
        logger.exception("Book generation failed for %s", book_id)
        job_manager.update_job(
            job_id,
            status="failed",
            stage="error",
            error=str(exc),
            message=f"Generation failed: {exc}",
        )


def _refresh_toc_if_present(
    storage: ProjectStorage,
    book: BookProject,
    pages: List[PageData],
    project_dir,
) -> None:
    from app.schemas.book import ElementStyle, ElementType, PageElement

    for page in pages:
        if page.page_type == PageType.TABLE_OF_CONTENTS:
            from app.services.book.migration import group_toc_entries

            toc_items = group_toc_entries(pages)
            # Keep background card & header/footer, replace body with crisp aligned rows
            base_els = [
                el for el in page.elements
                if not el.element_id.startswith("toc_row_") and el.element_id != "toc_body"
            ]
            row_y = 44.0
            row_step = min(14.5, 210.0 / max(1, len(toc_items)))
            b_font = book.config.body_font or "Segoe UI"
            primary = book.config.primary_color or "#1B7F5C"
            for idx, (title, pg_num) in enumerate(toc_items):
                if row_y > 252.0:
                    break
                base_els.append(
                    PageElement(
                        element_id=f"toc_row_num_{idx}",
                        element_type=ElementType.TEXT,
                        layer="Body Text",
                        x_mm=24,
                        y_mm=row_y,
                        width_mm=10,
                        height_mm=7,
                        style=ElementStyle(font_family=b_font, font_size=10.5, font_weight="bold", color=primary),
                        content=f"{idx + 1:02d}",
                    )
                )
                base_els.append(
                    PageElement(
                        element_id=f"toc_row_title_{idx}",
                        element_type=ElementType.TEXT,
                        layer="Body Text",
                        x_mm=34,
                        y_mm=row_y,
                        width_mm=134,
                        height_mm=8,
                        style=ElementStyle(font_family=b_font, font_size=11, font_weight="bold", color="#0F172A"),
                        content=title,
                    )
                )
                base_els.append(
                    PageElement(
                        element_id=f"toc_row_page_{idx}",
                        element_type=ElementType.TEXT,
                        layer="Body Text",
                        x_mm=170,
                        y_mm=row_y,
                        width_mm=16,
                        height_mm=8,
                        style=ElementStyle(font_family=b_font, font_size=11, font_weight="bold", text_align="right", color=primary),
                        content=pg_num,
                    )
                )
                base_els.append(
                    PageElement(
                        element_id=f"toc_row_rule_{idx}",
                        element_type=ElementType.LINE,
                        layer="Decorative Elements",
                        x_mm=24,
                        y_mm=row_y + 9.5,
                        width_mm=162,
                        height_mm=0.4,
                        style=ElementStyle(stroke="#E2E8F0", stroke_width=0.4),
                    )
                )
                row_y += row_step
            page.elements = base_els
            page.content_data["toc_text"] = "\n".join(f"{t} — {p}" for t, p in toc_items)
            storage.save_page(page)
            svg_text = render_page_to_svg(page, project_dir=project_dir)
            atomic_write_text(project_dir / "svg" / f"{page.page_id}.svg", svg_text, backup=False)
