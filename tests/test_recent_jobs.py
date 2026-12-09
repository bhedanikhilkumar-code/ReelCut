import os
import time

from fastapi.testclient import TestClient

from app.core import store
from app.core.config import settings
from app.core.models import JobOptions


def test_recent_jobs_newest_first(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    a = store.create("https://youtu.be/a", JobOptions())
    b = store.create("https://youtu.be/b", JobOptions())
    old = time.time() - 100
    os.utime(tmp_path / a.id / "job.json", (old, old))
    from app.main import create_app

    client = TestClient(create_app())
    ids = [j["id"] for j in client.get("/jobs").json()]
    assert ids[:2] == [b.id, a.id]
    assert len(client.get("/jobs?limit=1").json()) == 1


def test_index_has_no_nested_loaders():
    from pathlib import Path

    html = (Path(__file__).parents[1] / "app" / "static" / "index.html").read_text(encoding="utf-8")
    assert "loadInstagram();" in html and "loadYouTube();" in html
