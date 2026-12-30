from io import BytesIO
from pathlib import Path
import sys

from fastapi.testclient import TestClient
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.dependencies import get_storage
from app.main import app
from app.schemas.book import (
    BlockType,
    BookConfig,
    BookOutline,
    BookProject,
    ContentBlock,
    OutlinePageSpec,
    PageData,
    PageType,
)
from app.services.assets.asset_manager import (
    _book_illustration_seed,
    _resolve_book_illustration_mode,
    _upscale_if_low_res,
)
from app.services.job_queue import WorkerSettings
from app.services.jobs import job_manager
from app.services.qa.vision_critic import MAX_CRITIC_ITERATIONS, critique_and_fix_pages
from app.services.storage.json_storage import LocalJsonProjectStorage


def _make_book(book_id: str = "p5_book") -> BookProject:
    return BookProject(
        book_id=book_id,
        config=BookConfig(
            title="Phase 5 Book",
            subject="Science",
            grade="Grade 3",
            age_group="8-9 years",
            language="English",
        ),
    )


def test_outline_approval_and_page_lock_versions(tmp_path):
    storage = LocalJsonProjectStorage(tmp_path)
    app.dependency_overrides[get_storage] = lambda: storage
    try:
        book = _make_book("p5_api")
        storage.create_book(book)
        outline = BookOutline(
            book_id=book.book_id,
            pages=[OutlinePageSpec(page_number=1, page_type=PageType.EXPLANATION, title="Intro")],
        )
        storage.save_outline(outline)

        client = TestClient(app)
        # Approve outline
        res = client.post(f"/api/v1/books/{book.book_id}/outline/approve")
        assert res.status_code == 200
        assert res.json()["approved"] is True

        # Editing outline resets approval
        res_edit = client.put(f"/api/v1/books/{book.book_id}/outline", json=outline.model_dump())
        assert res_edit.status_code == 200
        assert res_edit.json()["approved"] is False

        # Save page, edit it -> creates version snapshot, lock -> blocks edit/regen, unlock -> restore
        p1 = PageData(
            page_id="p1",
            book_id=book.book_id,
            page_number=1,
            page_type=PageType.EXPLANATION,
            template_id="lesson",
            title="Original Title",
            blocks=[ContentBlock(block_id="b1", block_type=BlockType.PARAGRAPH, slot="main", text="Initial text.")],
        )
        storage.save_page(p1)

        p1_v2 = p1.model_copy(deep=True)
        p1_v2.title = "Updated Title"
        upd = client.put(f"/api/v1/books/{book.book_id}/pages/p1", json=p1_v2.model_dump())
        assert upd.status_code == 200

        versions = client.get(f"/api/v1/books/{book.book_id}/pages/p1/versions").json()
        assert len(versions) >= 1
        assert versions[0]["title"] == "Original Title"

        # Lock page
        lk = client.post(f"/api/v1/books/{book.book_id}/pages/p1/lock", json={"locked": True})
        assert lk.status_code == 200
        assert lk.json()["locked"] is True

        # Locked page rejects edit & regenerate
        p1_v3 = p1_v2.model_copy(deep=True)
        p1_v3.locked = True
        assert client.put(f"/api/v1/books/{book.book_id}/pages/p1", json=p1_v3.model_dump()).status_code == 409
        assert client.post(f"/api/v1/books/{book.book_id}/pages/p1/regenerate", json={"mode": "text"}).status_code == 409

        # Unlock and restore version
        client.post(f"/api/v1/books/{book.book_id}/pages/p1/lock", json={"locked": False})
        rest = client.post(f"/api/v1/books/{book.book_id}/pages/p1/restore/{versions[0]['version_id']}")
        assert rest.status_code == 200
        assert rest.json()["title"] == "Original Title"
    finally:
        app.dependency_overrides.clear()


def test_arq_worker_settings_and_sse_job_stream():
    assert hasattr(WorkerSettings, "functions")
    job = job_manager.create_job("sse_book", "generate_book", "Queued")
    job_manager.update_job(job.job_id, status="completed", progress_percent=100, message="Done")

    client = TestClient(app)
    with client.stream("GET", f"/api/v1/jobs/{job.job_id}/stream") as resp:
        assert resp.status_code == 200
        body = "".join(resp.iter_text())
        assert "data:" in body
        assert '"progress_percent":100' in body or '"progress_percent": 100' in body


def test_vision_critic_max_two_iterations_and_fixes():
    book = _make_book()
    p1 = PageData(
        page_id="p1",
        book_id=book.book_id,
        page_number=1,
        page_type=PageType.EXPLANATION,
        template_id="lesson",
        title="Solar System",
        blocks=[ContentBlock(block_id="b1", block_type=BlockType.PARAGRAPH, slot="main", text="Planets orbit the Sun.")],
    )
    calls = {"n": 0}

    def _fake_vision(png_bytes: bytes, bk: BookProject, pg: PageData):
        calls["n"] += 1
        assert len(png_bytes) > 100
        return {
            "scores": {"alignment": 4, "spacing_consistency": 2, "hierarchy": 4, "readability": 4, "similarity_to_reference": 4},
            "issues": [{"category": "spacing_consistency", "action": "tighten_spacing", "detail": "Too loose"}],
        }

    fixed, logs = critique_and_fix_pages(book, [p1], vision_fn=_fake_vision)
    assert calls["n"] == MAX_CRITIC_ITERATIONS
    assert len(logs) == MAX_CRITIC_ITERATIONS
    assert fixed[0].metadata.get("section_gap_override_mm") == 4.0


def test_illustration_seed_mode_and_upscaling(tmp_path):
    storage = LocalJsonProjectStorage(tmp_path)
    book = _make_book("illus_book")
    storage.create_book(book)

    assert _book_illustration_seed("illus_book") == _book_illustration_seed("illus_book")
    mode = _resolve_book_illustration_mode(book, storage, cf_configured=True)
    assert mode == "cloudflare"
    assert book.config.reference_blueprint["illustration_mode"] == "cloudflare"

    buf = BytesIO()
    Image.new("RGB", (256, 256), color=(10, 120, 90)).save(buf, format="PNG")
    upscaled_bytes = _upscale_if_low_res(buf.getvalue(), min_dim=1024)
    with Image.open(BytesIO(upscaled_bytes)) as im:
        assert min(im.size) >= 1024
