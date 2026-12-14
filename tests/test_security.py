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


def test_upload_over_limit_is_refused_and_cleaned_up(client, monkeypatch):
    monkeypatch.setattr(settings, "max_upload_mb", 1)
    res = client.post("/jobs/upload", files={"file": ("big.mp4", b"x" * (1024 * 1024 + 10))})
    assert res.status_code == 413
    assert "too large" in res.json()["detail"]
    assert not any(p.is_dir() for p in settings.storage_dir.iterdir())  # no half-made job left


@pytest.mark.parametrize("route", ["/music", "/media"])
def test_asset_over_limit_is_refused(client, monkeypatch, route):
    monkeypatch.setattr(settings, "max_asset_mb", 1)
    name = "a.mp3" if route == "/music" else "a.png"
    res = client.post(route, files={"file": (name, b"x" * (1024 * 1024 + 10))})
    assert res.status_code == 413
    folder = settings.storage_dir / route.strip("/")
    assert not (folder / name).exists()


def test_asset_names_are_reduced_to_a_bare_file_name(client):
    res = client.post("/music", files={"file": ("../../evil.mp3", b"x")})
    assert res.status_code == 201 and res.json()["name"] == "evil.mp3"
    assert (settings.storage_dir / "music" / "evil.mp3").exists()
    assert client.delete("/media/..%2f..%2fjob.json").status_code == 404


def test_overlong_or_non_http_urls_are_refused(client):
    from app.services.downloader import is_supported_url

    assert not is_supported_url("https://example.com/" + "a" * 3000)
    assert not is_supported_url("file:///etc/passwd")
    assert not is_supported_url("javascript:alert(1)")
    assert client.post("/jobs", json={"url": "https://e.com/" + "a" * 3000}).status_code == 422
    assert client.post("/watch", json={"url": "ftp://example.com/x"}).status_code == 422


def test_option_lists_are_capped(client):
    res = client.post("/jobs", json={"url": "https://youtu.be/abcdefgh", "vocabulary": ["w"] * 501})
    assert res.status_code == 422
