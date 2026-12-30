import pytest
from fastapi.testclient import TestClient

from app.core.dependencies import get_storage
from app.main import app
from app.services.storage.json_storage import LocalJsonProjectStorage


@pytest.fixture()
def client(tmp_path):
    storage = LocalJsonProjectStorage(tmp_path / "storage")
    app.dependency_overrides[get_storage] = lambda: storage
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def test_health(client):
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_book_crud(client):
    payload = {
        "config": {
            "title": "Environmental Science for Kids",
            "subject": "Science",
            "topic": "Environment",
            "age_group": "6-8 years",
            "grade": "Primary",
            "language": "English",
            "page_count": 8,
        },
        "input_mode": "prompt",
        "prompt_text": "Teach kids about the environment.",
    }
    create_res = client.post("/api/v1/books", json=payload)
    assert create_res.status_code == 201
    book = create_res.json()
    book_id = book["book_id"]
    assert book["config"]["title"] == "Environmental Science for Kids"

    list_res = client.get("/api/v1/books")
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1

    get_res = client.get(f"/api/v1/books/{book_id}")
    assert get_res.status_code == 200
    assert get_res.json()["book_id"] == book_id

    patch_res = client.patch(f"/api/v1/books/{book_id}", json={"prompt_text": "Updated prompt"})
    assert patch_res.status_code == 200
    assert patch_res.json()["prompt_text"] == "Updated prompt"

    del_res = client.delete(f"/api/v1/books/{book_id}")
    assert del_res.status_code == 200
    assert client.get(f"/api/v1/books/{book_id}").status_code == 404


def test_provider_status(client):
    res = client.get("/api/v1/settings/providers")
    assert res.status_code == 200
    data = res.json()
    assert "text_providers" in data
    assert "image_providers" in data
    assert any(p["id"] == "local" and p["configured"] for p in data["text_providers"])
