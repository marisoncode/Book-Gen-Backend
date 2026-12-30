import asyncio
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.core.dependencies import get_storage
from app.main import app
from app.services.book.pipeline import run_full_book_generation
from app.services.illustrator.client import build_svg_package
from app.services.storage.json_storage import LocalJsonProjectStorage


@pytest.fixture()
def env(tmp_path):
    storage = LocalJsonProjectStorage(tmp_path / "storage")
    app.dependency_overrides[get_storage] = lambda: storage
    with TestClient(app) as client:
        yield client, storage
    app.dependency_overrides.clear()


def test_environmental_science_8_page_pipeline(env):
    client, storage = env

    # 1. Create book with acceptance test settings
    res = client.post(
        "/api/v1/books",
        json={
            "config": {
                "title": "Environmental Science for Kids",
                "subject": "Environmental Science",
                "topic": "Our Environment",
                "age_group": "6-8 years",
                "grade": "Primary",
                "language": "English",
                "page_count": 8,
                "page_size": "A4",
                "illustration_style": "Friendly educational illustrations",
            },
            "input_mode": "prompt",
            "prompt_text": (
                "Create an 8-page children's workbook on Environmental Science: "
                "cover, introduction & objectives, what is the environment, "
                "components of the environment diagram, short story, MCQ quiz, "
                "matching & coloring activity, and revision + answer key."
            ),
            "script_text": "",
        },
    )
    assert res.status_code == 201
    book_id = res.json()["book_id"]

    # 2. Upload TXT source
    up = client.post(
        f"/api/v1/books/{book_id}/sources/upload",
        files={"file": ("notes.txt", b"Air, water, soil, plants, and animals form our environment.", "text/plain")},
    )
    assert up.status_code == 200

    # 3. Analyze source
    an = client.post(f"/api/v1/books/{book_id}/sources/analyze")
    assert an.status_code == 200
    assert an.json()["main_topic"]

    # 4. Generate 8-page outline
    ol = client.post(f"/api/v1/books/{book_id}/outline/generate")
    assert ol.status_code == 200
    assert len(ol.json()["pages"]) == 8

    # 5. Run full generation pipeline directly
    asyncio.run(run_full_book_generation(storage, book_id, "job_test_e2e"))

    pages = storage.list_pages(book_id)
    assert len(pages) == 8
    assert [p.page_number for p in pages] == list(range(1, 9))

    project_dir = storage.get_project_dir(book_id)
    for p in pages:
        svg_file = project_dir / "svg" / f"{p.page_id}.svg"
        assert svg_file.exists()
        svg_content = svg_file.read_text(encoding="utf-8")
        assert 'width="210.0mm"' in svg_content
        assert 'height="297.0mm"' in svg_content
        assert "<text " in svg_content

    # 6. Validate book
    val_res = client.post(f"/api/v1/books/{book_id}/validate")
    assert val_res.status_code == 200
    report = val_res.json()
    assert report["passed"] is True
    assert len(report["critical_errors"]) == 0

    # 7. SVG package zip
    pkg_zip = build_svg_package(storage, book_id)
    assert pkg_zip.exists() and pkg_zip.stat().st_size > 500
