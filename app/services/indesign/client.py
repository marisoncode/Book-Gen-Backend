from __future__ import annotations

import asyncio
import logging
import socket
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

import httpx

from app.core.config import settings
from app.schemas.book import BookStatus, utc_now_iso
from app.services.design.border_generator import ensure_book_border_file
from app.services.jobs import job_manager
from app.services.storage.base import ProjectStorage
from app.services.validation.validator import validate_book_project

logger = logging.getLogger(__name__)


def _ensure_indesign_bridge_running() -> None:
    try:
        with socket.create_connection(("127.0.0.1", 8766), timeout=0.3):
            return
    except OSError:
        pass
    repo_root = Path(__file__).resolve().parents[4]
    script = repo_root / "indesign-bridge" / "bridge.py"
    if script.exists():
        subprocess.Popen(
            [sys.executable, str(script)],
            cwd=str(repo_root),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


async def check_indesign_bridge_health() -> Dict[str, Any]:
    _ensure_indesign_bridge_running()
    url = f"{settings.INDESIGN_BRIDGE_URL.rstrip('/')}/status"
    headers = {"X-Bridge-Token": settings.INDESIGN_BRIDGE_TOKEN}
    for _ in range(3):
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(url, headers=headers)
                if resp.status_code == 200:
                    data = resp.json()
                    data["bridge_online"] = True
                    return data
        except Exception as exc:
            logger.debug("InDesign bridge check retry: %s", exc)
        await asyncio.sleep(0.5)
    return {
        "bridge_online": False,
        "indesign_installed": False,
        "indesign_running": False,
        "indesign_path": None,
        "message": "Local InDesign bridge is not running on " + settings.INDESIGN_BRIDGE_URL,
    }


async def run_indesign_export_job(
    storage: ProjectStorage,
    book_id: str,
    job_id: str,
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
            message="Validating pages and preparing unique book border...",
        )

        bridge_status = await check_indesign_bridge_health()
        report = validate_book_project(
            storage,
            book,
            bridge_available=True,
        )
        if not report.passed:
            job_manager.update_job(
                job_id,
                status="failed",
                stage="validation_failed",
                error="Critical validation errors remain. Fix them before exporting.",
            )
            return

        if not bridge_status.get("bridge_online"):
            job_manager.update_job(
                job_id,
                status="failed",
                stage="bridge_offline",
                error="Local Adobe InDesign bridge is offline. Run: python indesign-bridge/bridge.py",
            )
            return

        if not bridge_status.get("indesign_installed"):
            job_manager.update_job(
                job_id,
                status="failed",
                stage="indesign_missing",
                error="Adobe InDesign is not installed on this machine.",
            )
            return

        project_dir = storage.get_project_dir(book_id)
        border_svg_path = ensure_book_border_file(project_dir, book)
        output_indd = (project_dir / "exports" / "book.indd").resolve()
        output_indd.parent.mkdir(parents=True, exist_ok=True)

        pages = storage.list_pages(book_id)
        pages_payload: List[Dict[str, Any]] = []
        for p in pages:
            p_dict = p.model_dump()
            for el in p_dict.get("elements", []):
                if el.get("asset_path"):
                    el["asset_abs_path"] = str((project_dir / el["asset_path"]).resolve())
            pages_payload.append(p_dict)

        job_manager.update_job(
            job_id,
            stage="exporting_indd",
            progress_percent=50,
            message="Building multi-page Adobe InDesign (.indd) document with Master Page border...",
        )

        payload = {
            "book_id": book_id,
            "title": book.config.title,
            "width_mm": book.config.dimensions.width_mm,
            "height_mm": book.config.dimensions.height_mm,
            "margin_top_mm": book.config.dimensions.margin_top_mm,
            "margin_bottom_mm": book.config.dimensions.margin_bottom_mm,
            "margin_inner_mm": book.config.dimensions.margin_inner_mm,
            "margin_outer_mm": book.config.dimensions.margin_outer_mm,
            "primary_color": book.config.primary_color,
            "secondary_color": book.config.secondary_color,
            "border_svg_path": str(border_svg_path.resolve()),
            "output_indd_path": str(output_indd),
            "pages": pages_payload,
        }

        url = f"{settings.INDESIGN_BRIDGE_URL.rstrip('/')}/export"
        headers = {"X-Bridge-Token": settings.INDESIGN_BRIDGE_TOKEN}
        async with httpx.AsyncClient(timeout=180.0) as client:
            resp = await client.post(url, headers=headers, json=payload)

        if resp.status_code != 200:
            job_manager.update_job(
                job_id,
                status="failed",
                stage="bridge_error",
                error=f"InDesign bridge error: {resp.text}",
            )
            return

        res_data = resp.json()
        if not res_data.get("verified") or not output_indd.exists():
            job_manager.update_job(
                job_id,
                status="failed",
                stage="verification_failed",
                error=res_data.get("error", "Exported .indd file could not be verified."),
            )
            return

        book.last_export_path = str(output_indd)
        book.last_export_at = utc_now_iso()
        book.status = BookStatus.EXPORTED
        storage.update_book(book)

        job_manager.update_job(
            job_id,
            status="completed",
            stage="completed",
            progress_percent=100,
            message=f"Verified native Adobe InDesign .indd exported ({output_indd.stat().st_size} bytes).",
            result=res_data,
        )
    except Exception as exc:
        logger.exception("InDesign export failed for %s", book_id)
        job_manager.update_job(job_id, status="failed", stage="error", error=str(exc))
