from __future__ import annotations

import asyncio
import logging
import shutil
import socket
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any, Dict, List

import httpx

from app.core.config import settings
from app.schemas.book import BookProject, BookStatus, utc_now_iso
from app.services.jobs import job_manager
from app.services.storage.base import ProjectStorage
from app.services.validation.validator import validate_book_project

logger = logging.getLogger(__name__)


def _ensure_illustrator_bridge_running() -> None:
    try:
        with socket.create_connection(("127.0.0.1", 8765), timeout=0.3):
            return
    except OSError:
        pass
    repo_root = Path(__file__).resolve().parents[4]
    script = repo_root / "illustrator-bridge" / "bridge.py"
    if script.exists():
        subprocess.Popen(
            [sys.executable, str(script)],
            cwd=str(repo_root),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


async def check_bridge_health() -> Dict[str, Any]:
    _ensure_illustrator_bridge_running()
    url = f"{settings.ILLUSTRATOR_BRIDGE_URL.rstrip('/')}/status"
    headers = {"X-Bridge-Token": settings.ILLUSTRATOR_BRIDGE_TOKEN}
    for _ in range(3):
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(url, headers=headers)
                if resp.status_code == 200:
                    data = resp.json()
                    data["bridge_online"] = True
                    return data
        except Exception as exc:
            logger.debug("Illustrator bridge check retry: %s", exc)
        await asyncio.sleep(0.5)
    return {
        "bridge_online": False,
        "illustrator_installed": False,
        "illustrator_running": False,
        "illustrator_path": None,
        "message": "Local Illustrator bridge is not running on " + settings.ILLUSTRATOR_BRIDGE_URL,
    }


def build_svg_package(storage: ProjectStorage, book_id: str) -> Path:
    project_dir = storage.get_project_dir(book_id)
    svg_dir = project_dir / "svg"
    pkg_dir = project_dir / "exports" / "svg-package"
    pkg_dir.mkdir(parents=True, exist_ok=True)
    zip_path = pkg_dir / f"{book_id}_svg_package.zip"

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for svg_file in sorted(svg_dir.glob("*.svg")):
            zf.write(svg_file, arcname=f"svg/{svg_file.name}")
        assets_dir = project_dir / "assets"
        if assets_dir.exists():
            for asset_file in assets_dir.rglob("*"):
                if asset_file.is_file():
                    zf.write(asset_file, arcname=str(asset_file.relative_to(project_dir)))
        book_json = project_dir / "book.json"
        if book_json.exists():
            zf.write(book_json, arcname="book.json")
    return zip_path


async def run_illustrator_export_job(
    storage: ProjectStorage,
    book_id: str,
    job_id: str,
    outline_text: bool = False,
) -> None:
    try:
        book = storage.get_book(book_id)
        if not book:
            job_manager.update_job(job_id, status="failed", error="Book not found")
            return

        job_manager.update_job(
            job_id,
            status="running",
            stage="validating",
            progress_percent=15,
            message="Validating book pages and SVG files...",
        )

        bridge_status = await check_bridge_health()
        report = validate_book_project(
            storage,
            book,
            bridge_available=bool(bridge_status.get("bridge_online")),
        )
        if not report.passed:
            job_manager.update_job(
                job_id,
                status="failed",
                stage="validation_failed",
                error="Critical validation errors remain. Fix them before exporting.",
                result={"validation": report.model_dump()},
            )
            return

        # Always prepare SVG package as deliverable
        pkg_zip = build_svg_package(storage, book_id)

        if not bridge_status.get("bridge_online"):
            job_manager.update_job(
                job_id,
                status="failed",
                stage="bridge_offline",
                error=(
                    "Local Adobe Illustrator bridge is offline. Start illustrator-bridge/bridge.py "
                    "to export native .ai files. Your SVG package is ready for download."
                ),
                result={"svg_package_path": str(pkg_zip)},
            )
            return

        if not bridge_status.get("illustrator_installed"):
            job_manager.update_job(
                job_id,
                status="failed",
                stage="illustrator_missing",
                error="Adobe Illustrator is not installed on this machine. SVG package created instead.",
                result={"svg_package_path": str(pkg_zip)},
            )
            return

        job_manager.update_job(
            job_id,
            stage="exporting_ai",
            progress_percent=45,
            message="Sending A4 SVG pages to Adobe Illustrator via local bridge...",
        )

        pages = storage.list_pages(book_id)
        project_dir = storage.get_project_dir(book_id)
        output_ai = (project_dir / "exports" / "book.ai").resolve()
        output_ai.parent.mkdir(parents=True, exist_ok=True)

        svg_pages: List[Dict[str, Any]] = []
        for p in pages:
            svg_path = (project_dir / "svg" / f"{p.page_id}.svg").resolve()
            svg_pages.append(
                {
                    "page_number": p.page_number,
                    "title": p.title,
                    "page_type": p.page_type.value,
                    "artboard_name": f"{p.page_number:02d}_{p.page_type.value.title()}",
                    "svg_path": str(svg_path),
                }
            )

        payload = {
            "book_id": book_id,
            "title": book.config.title,
            "width_mm": book.config.dimensions.width_mm,
            "height_mm": book.config.dimensions.height_mm,
            "output_ai_path": str(output_ai),
            "outline_text": outline_text,
            "pages": svg_pages,
        }

        url = f"{settings.ILLUSTRATOR_BRIDGE_URL.rstrip('/')}/export"
        headers = {"X-Bridge-Token": settings.ILLUSTRATOR_BRIDGE_TOKEN}
        async with httpx.AsyncClient(timeout=180.0) as client:
            resp = await client.post(url, headers=headers, json=payload)

        if resp.status_code != 200:
            job_manager.update_job(
                job_id,
                status="failed",
                stage="bridge_error",
                error=f"Illustrator bridge error: {resp.text}",
            )
            return

        res_data = resp.json()
        if not res_data.get("verified") or not output_ai.exists() or output_ai.stat().st_size == 0:
            job_manager.update_job(
                job_id,
                status="failed",
                stage="verification_failed",
                error=res_data.get("error", "Exported .ai file could not be verified on disk."),
            )
            return

        book.last_export_path = str(output_ai)
        book.last_export_at = utc_now_iso()
        book.status = BookStatus.EXPORTED
        storage.update_book(book)

        job_manager.update_job(
            job_id,
            status="completed",
            stage="completed",
            progress_percent=100,
            message=f"Verified native Adobe Illustrator file exported ({output_ai.stat().st_size} bytes).",
            result={
                "output_ai_path": str(output_ai),
                "file_size_bytes": output_ai.stat().st_size,
                "artboard_count": len(svg_pages),
                "svg_package_path": str(pkg_zip),
            },
        )
    except Exception as exc:
        logger.exception("Illustrator export failed for %s", book_id)
        job_manager.update_job(
            job_id,
            status="failed",
            stage="error",
            error=str(exc),
        )
