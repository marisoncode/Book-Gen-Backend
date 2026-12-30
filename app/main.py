from contextlib import asynccontextmanager
import logging
import os
from pathlib import Path
import socket
import subprocess
import sys
from typing import List

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.logging import setup_logging

setup_logging()
logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)

_bridge_procs: List[subprocess.Popen] = []


def _is_port_open(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def _maybe_start_local_bridge(script_rel: str, port: int) -> None:
    if _is_port_open("127.0.0.1", port):
        return
    repo_root = Path(__file__).resolve().parents[2]
    bridge_script = repo_root / script_rel
    if not bridge_script.exists():
        return
    try:
        proc = subprocess.Popen(
            [sys.executable, str(bridge_script)],
            cwd=str(repo_root),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        _bridge_procs.append(proc)
        logger.info("Auto-started local bridge %s on port %d (PID %d)", script_rel, port, proc.pid)
    except Exception as exc:
        logger.warning("Could not auto-start %s: %s", script_rel, exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.services.jobs import job_manager
    job_manager.mark_stale_jobs_failed()
    # Adobe Illustrator / InDesign bridges disabled (HTML/PDF export only)
    try:
        yield
    finally:
        for proc in _bridge_procs:
            if proc.poll() is None:
                proc.terminate()
        _bridge_procs.clear()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    openapi_url=f"{settings.API_V1_PREFIX}/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.API_V1_PREFIX)
