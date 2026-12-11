"""Scheduler, posting router and channel auto-import."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.models import ClipOut, JobOptions, JobStatus
from app.services import posting, scheduler, watcher


@pytest.fixture()
def env(tmp_path, monkeypatch):
    from app.core import store
    from app.main import app

    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    job = store.create("upload:x.mp4", JobOptions())
    (store.job_dir(job.id) / "clips").mkdir(parents=True)
    (store.job_dir(job.id) / "clips" / "clip_0.mp4").write_bytes(b"v")
    store.update(job, status=JobStatus.done, clips=[ClipOut(index=0, start=0, end=5, score=1, text="t", title="A")])
    return TestClient(app), job


def test_schedule_api_and_run_due(env, monkeypatch):
    c, job = env
    posted = []
    monkeypatch.setitem(posting.PLATFORMS, "youtube", lambda j, n, a, **k: posted.append((j.id, n, a)) or "https://youtu.be/x")
    soon = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()
    assert c.post("/schedule", json={"job_id": job.id, "n": 0, "platform": "youtube", "when": "2026-12-12T10:00:00"}).status_code == 422
    assert c.post("/schedule", json={"job_id": job.id, "n": 0, "platform": "myspace", "when": soon}).status_code == 422
    item = c.post("/schedule", json={"job_id": job.id, "n": 0, "platform": "youtube", "when": soon, "account": "brand2"}).json()
    assert scheduler.run_due() == []  # not due yet
    done = scheduler.run_due(datetime.now(timezone.utc) + timedelta(minutes=6))
    assert done[0]["status"] == "posted" and posted == [(job.id, 0, "brand2")]
    assert c.get("/schedule").json()[0]["url"] == "https://youtu.be/x"
    assert c.delete(f"/schedule/{item['id']}").status_code == 404  # already posted
    assert "youtube" in c.get("/schedule/platforms").json()


def test_failed_post_is_recorded(env, monkeypatch):
    _, job = env

    def boom(*a, **k):
        raise posting.PostError("YouTube is not connected yet")

    monkeypatch.setitem(posting.PLATFORMS, "youtube", boom)
    scheduler.add(job.id, 0, "youtube", datetime.now(timezone.utc).isoformat())
    assert scheduler.run_due()[0]["error"] == "YouTube is not connected yet"


def test_post_now_endpoint(env):
    c, job = env
    assert c.post(f"/jobs/{job.id}/clips/0/post/youtube").status_code == 409  # not connected
    assert c.post(f"/jobs/{job.id}/clips/0/post/nope").status_code == 422


def test_watcher_only_clips_new_uploads(env, monkeypatch):
    feed = [{"url": "https://youtu.be/old1", "title": "Old"}]
    monkeypatch.setattr(watcher, "latest", lambda url, limit=5: list(feed))
    item = watcher.add("https://www.youtube.com/@me", {"clips": 2}, 60)
    assert item["seen"] == ["https://youtu.be/old1"] and watcher.feed_url("https://www.youtube.com/@me") == "https://www.youtube.com/@me/videos"
    started = []
    assert watcher.run_due(started.append) == 0  # interval not passed
    feed.insert(0, {"url": "https://youtu.be/new1", "title": "New"})
    assert watcher.run_due(started.append, now=item["last"] + 3601) == 1
    assert started[0].source == "https://youtu.be/new1" and started[0].options.clips == 2


def test_watch_api(env, monkeypatch):
    c, _ = env
    monkeypatch.setattr(watcher, "latest", lambda url, limit=5: [])
    w = c.post("/watch", json={"url": "https://www.youtube.com/@me", "options": {"clips": 2}}).json()
    assert "seen" not in w and c.get("/watch").json()[0]["url"] == "https://www.youtube.com/@me"
    c.delete(f"/watch/{w['id']}")
    assert c.get("/watch").json() == []
