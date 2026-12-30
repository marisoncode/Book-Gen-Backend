from __future__ import annotations

import asyncio
import json
import sqlite3
import uuid
from pathlib import Path
from threading import Lock
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple

from app.core.config import settings
from app.schemas.book import JobInfo, utc_now_iso


class JobManager:
    def __init__(self, db_path: Optional[Path] = None) -> None:
        self._db_path = Path(db_path) if db_path is not None else (Path(settings.STORAGE_ROOT) / "jobs.db")
        self._lock = Lock()
        self._subscribers: Dict[str, List[Tuple[asyncio.AbstractEventLoop, asyncio.Queue]]] = {}
        self._initialized = False

    def _connect(self) -> sqlite3.Connection:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self._db_path), timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        if not self._initialized:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    book_id TEXT NOT NULL,
                    job_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    stage TEXT NOT NULL,
                    progress_percent INTEGER NOT NULL,
                    message TEXT NOT NULL,
                    result_json TEXT,
                    error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_book_id ON jobs(book_id)")
            self._initialized = True
        return conn

    @staticmethod
    def _row_to_job(row: sqlite3.Row) -> JobInfo:
        result = json.loads(row["result_json"]) if row["result_json"] else None
        return JobInfo(
            job_id=row["job_id"],
            book_id=row["book_id"],
            job_type=row["job_type"],
            status=row["status"],
            stage=row["stage"],
            progress_percent=row["progress_percent"],
            message=row["message"],
            result=result,
            error=row["error"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def mark_stale_jobs_failed(self) -> int:
        now = utc_now_iso()
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE jobs
                SET status = 'failed',
                    stage = 'failed',
                    message = 'Interrupted by server restart',
                    error = COALESCE(error, 'Interrupted by server restart'),
                    updated_at = ?
                WHERE status IN ('pending', 'running')
                """,
                (now,),
            )
            return cur.rowcount

    def create_job(self, book_id: str, job_type: str, message: str = "Queued") -> JobInfo:
        job_id = f"job_{uuid.uuid4().hex[:12]}"
        job = JobInfo(
            job_id=job_id,
            book_id=book_id,
            job_type=job_type,
            status="pending",
            stage="queued",
            progress_percent=0,
            message=message,
        )
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO jobs (
                    job_id, book_id, job_type, status, stage, progress_percent,
                    message, result_json, error, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job.job_id,
                    job.book_id,
                    job.job_type,
                    job.status,
                    job.stage,
                    job.progress_percent,
                    job.message,
                    json.dumps(job.result) if job.result is not None else None,
                    job.error,
                    job.created_at,
                    job.updated_at,
                ),
            )
        return job

    def update_job(
        self,
        job_id: str,
        *,
        status: Optional[str] = None,
        stage: Optional[str] = None,
        progress_percent: Optional[int] = None,
        message: Optional[str] = None,
        result: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None,
    ) -> Optional[JobInfo]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
            if not row:
                return None
            job = self._row_to_job(row)
            if status is not None:
                job.status = status
            if stage is not None:
                job.stage = stage
            if progress_percent is not None:
                job.progress_percent = max(0, min(100, progress_percent))
            if message is not None:
                job.message = message
            if result is not None:
                job.result = result
            if error is not None:
                job.error = error
            job.updated_at = utc_now_iso()
            conn.execute(
                """
                UPDATE jobs
                SET status = ?, stage = ?, progress_percent = ?, message = ?,
                    result_json = ?, error = ?, updated_at = ?
                WHERE job_id = ?
                """,
                (
                    job.status,
                    job.stage,
                    job.progress_percent,
                    job.message,
                    json.dumps(job.result) if job.result is not None else None,
                    job.error,
                    job.updated_at,
                    job.job_id,
                ),
            )
            snapshot = job.model_copy(deep=True)
            subs = list(self._subscribers.get(job_id, []))

        for loop, q in subs:
            try:
                loop.call_soon_threadsafe(q.put_nowait, snapshot)
            except Exception:
                pass
        return snapshot

    def get_job(self, job_id: str) -> Optional[JobInfo]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
            return self._row_to_job(row) if row else None

    def list_book_jobs(self, book_id: str) -> List[JobInfo]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM jobs WHERE book_id = ? ORDER BY created_at DESC",
                (book_id,),
            ).fetchall()
            return [self._row_to_job(r) for r in rows]

    async def subscribe(self, job_id: str) -> AsyncIterator[JobInfo]:
        loop = asyncio.get_running_loop()
        q: asyncio.Queue = asyncio.Queue()
        last_updated: Optional[str] = None
        with self._lock:
            self._subscribers.setdefault(job_id, []).append((loop, q))
        current = self.get_job(job_id)
        if current:
            last_updated = current.updated_at
            q.put_nowait(current.model_copy(deep=True))
        try:
            while True:
                try:
                    item: JobInfo = await asyncio.wait_for(q.get(), timeout=1.0)
                    last_updated = item.updated_at
                    yield item
                    if item.status in ("completed", "failed"):
                        break
                except asyncio.TimeoutError:
                    cur = self.get_job(job_id)
                    if cur and cur.updated_at != last_updated:
                        last_updated = cur.updated_at
                        yield cur
                        if cur.status in ("completed", "failed"):
                            break
        finally:
            with self._lock:
                subs = self._subscribers.get(job_id, [])
                self._subscribers[job_id] = [(l, qu) for (l, qu) in subs if qu is not q]


job_manager = JobManager()
