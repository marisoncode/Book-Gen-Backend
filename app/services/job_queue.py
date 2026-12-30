from __future__ import annotations

import logging
import os
from typing import Any, Optional

from fastapi import BackgroundTasks

from app.core.dependencies import get_storage
from app.services.book.pipeline import run_full_book_generation
from app.services.storage.base import ProjectStorage

logger = logging.getLogger(__name__)


async def arq_generate_book_task(ctx: dict[str, Any], book_id: str, job_id: str) -> None:
    """ARQ worker entrypoint for book generation."""
    storage = get_storage()
    await run_full_book_generation(storage, book_id, job_id)


def _redis_settings():
    from arq.connections import RedisSettings

    dsn = os.getenv("REDIS_URL", "").strip()
    if dsn:
        return RedisSettings.from_dsn(dsn)
    return None


class WorkerSettings:
    """Run via: arq app.services.job_queue.WorkerSettings"""

    functions = [arq_generate_book_task]
    redis_settings = _redis_settings()


async def enqueue_book_generation(
    storage: ProjectStorage,
    book_id: str,
    job_id: str,
    background_tasks: Optional[BackgroundTasks] = None,
) -> str:
    """
    Enqueues book generation onto ARQ/Redis when REDIS_URL is configured and reachable;
    otherwise falls back to FastAPI BackgroundTasks so local dev works without Redis.
    Returns backend used: 'arq' or 'background_tasks'.
    """
    rs = _redis_settings()
    if rs is not None:
        try:
            from arq import create_pool

            pool = await create_pool(rs)
            try:
                await pool.enqueue_job("arq_generate_book_task", book_id, job_id)
                logger.info("Enqueued job %s for book %s onto ARQ Redis queue", job_id, book_id)
                return "arq"
            finally:
                await pool.aclose()
        except Exception as exc:
            logger.warning("ARQ Redis unavailable (%s); falling back to BackgroundTasks", exc)

    if background_tasks is not None:
        background_tasks.add_task(run_full_book_generation, storage, book_id, job_id)
    else:
        import asyncio
        asyncio.create_task(run_full_book_generation(storage, book_id, job_id))
    return "background_tasks"
