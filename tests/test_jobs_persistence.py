import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.jobs import JobManager


def test_job_persists_across_instances(tmp_path: Path):
    db = tmp_path / "jobs.db"
    jm1 = JobManager(db_path=db)
    created = jm1.create_job("book_123", "generate", "Starting")
    jm1.update_job(created.job_id, status="running", stage="writing", progress_percent=40, message="Writing")

    jm2 = JobManager(db_path=db)
    loaded = jm2.get_job(created.job_id)
    assert loaded is not None
    assert loaded.book_id == "book_123"
    assert loaded.status == "running"
    assert loaded.progress_percent == 40
    assert len(jm2.list_book_jobs("book_123")) == 1


def test_stale_jobs_marked_failed_on_startup(tmp_path: Path):
    db = tmp_path / "jobs.db"
    jm1 = JobManager(db_path=db)
    j_pending = jm1.create_job("book_1", "generate")
    j_running = jm1.create_job("book_2", "generate")
    jm1.update_job(j_running.job_id, status="running", stage="writing")
    j_done = jm1.create_job("book_3", "generate")
    jm1.update_job(j_done.job_id, status="completed", stage="done", progress_percent=100)

    jm2 = JobManager(db_path=db)
    cleaned = jm2.mark_stale_jobs_failed()
    assert cleaned == 2

    assert jm2.get_job(j_pending.job_id).status == "failed"
    assert jm2.get_job(j_pending.job_id).message == "Interrupted by server restart"
    assert jm2.get_job(j_running.job_id).status == "failed"
    assert jm2.get_job(j_done.job_id).status == "completed"
