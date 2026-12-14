"""Regression tests for the hardening pass: unsafe ids, names, URLs and secrets."""
import pytest
from fastapi.testclient import TestClient

from app.core import store
from app.core.config import settings
from app.core.models import Job, JobOptions


@pytest.fixture
def client(tmp_path, monkeypatch):
    storage = tmp_path / "storage"
    storage.mkdir()
    monkeypatch.setattr(settings, "storage_dir", storage)
    from app.main import create_app

    return TestClient(create_app())


def test_job_id_cannot_escape_storage(client, tmp_path):
    # A job.json one level above the storage folder must never be reachable.
    outside = Job(id="outside", source="https://example.com/v.mp4", options=JobOptions())
    (tmp_path / "job.json").write_text(outside.model_dump_json(), encoding="utf-8")
    for bad in ("%2e%2e", "..%2fstorage", "a%5c..%5c.."):
        res = client.get(f"/jobs/{bad}")
        assert res.status_code == 404, bad
    assert store.get("..") is None
    assert store.get("../x") is None
    assert store.get("") is None


def test_job_dir_rejects_unsafe_ids(client):
    for bad in ("..", "../x", "a/b", "a\\b", "", "x" * 100):
        with pytest.raises(ValueError):
            store.job_dir(bad)


def test_unknown_clip_paths_404(client):
    assert client.get("/jobs/..%2f..%2fetc/clips/0/video").status_code == 404
    assert client.get("/share/..%2f..%2fx/video").status_code == 404
