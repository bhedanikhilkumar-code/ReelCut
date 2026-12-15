"""YouTube stats, trends and Google Drive need the extra scopes; without them a clear message."""
import json

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.models import ClipOut, JobOptions, JobStatus
from app.services import publisher


@pytest.fixture()
def env(tmp_path, monkeypatch):
    from app.core import store
    from app.main import app

    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    job = store.create("upload:x.mp4", JobOptions())
    (store.job_dir(job.id) / "clips").mkdir(parents=True)
    (store.job_dir(job.id) / "clips" / "clip_0.mp4").write_bytes(b"v")
    store.update(job, status=JobStatus.done, clips=[ClipOut(index=0, start=0, end=5, score=1, text="t", youtube_url="https://youtu.be/abc")])
    return TestClient(app), job


def test_not_connected_or_old_token(env, monkeypatch):
    c, job = env
    assert c.get(f"/jobs/{job.id}/stats").status_code == 409
    assert c.get("/jobs/trends/youtube").status_code == 409
    monkeypatch.setattr(publisher, "is_authorized", lambda *a: True)
    publisher.token_path().parent.mkdir(parents=True, exist_ok=True)
    publisher.token_path().write_text(json.dumps({"scopes": publisher.SCOPES}))
    r = c.post(f"/jobs/{job.id}/clips/0/drive")
    assert r.status_code == 409 and "Reconnect" in r.json()["detail"]
    assert set(publisher.EXTRA_SCOPES) - publisher.granted_scopes()


def test_stats_and_drive_with_mocks(env, monkeypatch):
    c, job = env
    monkeypatch.setattr(publisher, "video_stats", lambda urls: {"https://youtu.be/abc": {"viewCount": 1200, "likeCount": 30}})
    assert c.get(f"/jobs/{job.id}/stats").json() == {"0": {"viewCount": 1200, "likeCount": 30}}
    monkeypatch.setattr(publisher, "drive_upload", lambda path, name: "https://drive.google.com/file/d/1/view")
    j = c.post(f"/jobs/{job.id}/clips/0/drive").json()
    assert j["clips"][0]["social_urls"]["drive"].startswith("https://drive.google.com")
    monkeypatch.setattr(publisher, "trending", lambda region: [{"title": "T", "views": 5}])
    assert c.get("/jobs/trends/youtube?region=in").json()[0]["title"] == "T"
