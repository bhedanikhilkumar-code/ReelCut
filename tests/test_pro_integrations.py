"""API key and team access, webhooks and share links."""
import base64

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.models import ClipOut, JobOptions, JobStatus
from app.services import access, webhooks


@pytest.fixture()
def env(tmp_path, monkeypatch):
    from app.core import store
    from app.main import app

    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    job = store.create("upload:x.mp4", JobOptions())
    d = store.job_dir(job.id) / "clips"
    d.mkdir(parents=True)
    (d / "clip_0.mp4").write_bytes(b"video")
    store.update(job, status=JobStatus.done, clips=[ClipOut(index=0, start=0, end=5, score=1, text="t", title="Best bit",
                                                            video_url=f"/jobs/{job.id}/clips/0/video")])
    return TestClient(app), job


def test_access_rules(monkeypatch):
    h = {}
    assert access.allowed("/jobs", "10.0.0.5", h)  # nothing configured: open as before
    monkeypatch.setattr(settings, "api_key", "k1")
    assert access.allowed("/jobs", "127.0.0.1", h) and not access.allowed("/jobs", "10.0.0.5", h)
    assert access.allowed("/jobs", "10.0.0.5", {"x-api-key": "k1"}) and access.allowed("/jobs", "10.0.0.5", {"authorization": "Bearer k1"})
    assert access.allowed("/share/abc", "10.0.0.5", h) and not access.allowed("/jobs", "10.0.0.5", {"x-api-key": "no"})
    monkeypatch.setattr(settings, "users", "asha:pw1,ravi:pw2")
    good = {"authorization": "Basic " + base64.b64encode(b"ravi:pw2").decode()}
    bad = {"authorization": "Basic " + base64.b64encode(b"ravi:nope").decode()}
    assert access.allowed("/", "10.0.0.5", good) and not access.allowed("/", "10.0.0.5", bad)


def test_middleware_blocks_remote(env, monkeypatch):
    from app.main import app

    monkeypatch.setattr(settings, "api_key", "k1")
    remote = TestClient(app, client=("192.168.1.9", 5000))
    assert remote.get("/jobs").status_code == 401
    assert remote.get("/jobs", headers={"X-API-Key": "k1"}).status_code == 200
    assert remote.get("/health").status_code == 200


def test_webhook_payload_and_send(env, monkeypatch):
    _, job = env
    sent = {}

    class R:
        def raise_for_status(self):
            return None

    monkeypatch.setattr(webhooks.httpx, "post", lambda url, json, timeout: sent.update(url=url, body=json) or R())
    assert not webhooks.notify(job, "job.done")
    job.options.webhook_url = "https://hooks.example/1"
    assert webhooks.notify(job, "job.done")
    assert sent["url"] == "https://hooks.example/1" and sent["body"]["clips"][0]["title"] == "Best bit"
    with pytest.raises(ValueError):
        JobOptions(webhook_url="ftp://x")


def test_share_link_page_embed_video(env):
    c, job = env
    j = c.post(f"/jobs/{job.id}/clips/0/share").json()
    url = j["clips"][0]["share_url"]
    token = url.rsplit("/", 1)[1]
    page = c.get(f"/share/{token}")
    assert page.status_code == 200 and "Best bit" in page.text and "iframe" in page.text
    assert c.get(f"/share/{token}/embed").status_code == 200 and c.get(f"/share/{token}/video").content == b"video"
    assert c.post(f"/jobs/{job.id}/clips/0/share").json()["clips"][0]["share_url"] == url  # same link again
    c.delete(f"/share/{token}")
    assert c.get(f"/share/{token}").status_code == 404
