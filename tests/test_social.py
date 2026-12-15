"""TikTok, LinkedIn, X, Facebook, Threads, Bluesky and Pinterest posting with mocked official APIs; several accounts."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.models import ClipOut, JobOptions, JobStatus
from app.services import social


def handler(req: httpx.Request) -> httpx.Response:
    u = str(req.url)
    J = lambda d, **kw: httpx.Response(200, json=d, **kw)  # noqa: E731
    if "api.pinterest.com/v5/media/" in u:
        return J({"media_id": "pm1", "status": "succeeded"})
    if "api.pinterest.com/v5/media" in u:
        assert json.loads(req.content) == {"media_type": "video"}
        return J({"media_id": "pm1", "upload_url": "https://pinterest-media-upload.s3.amazonaws.com/",
                  "upload_parameters": {"key": "k1", "policy": "p"}})
    if "pinterest-media-upload" in u:
        assert b'name="key"' in req.content and b"video" in req.content
        return httpx.Response(204)
    if "api.pinterest.com/v5/pins" in u:
        body = json.loads(req.content)
        assert body["board_id"] == "b9" and body["media_source"]["media_id"] == "pm1" and body["title"]
        return httpx.Response(201, json={"id": "pin7"})
    if "tiktokapis" in u:
        return J({"data": {"publish_id": "p1", "upload_url": "https://upload.tiktok/1"}})
    if "upload.tiktok" in u or "rupload" in u or "li-upload" in u:
        return httpx.Response(200, headers={"etag": "e1"})
    if "initializeUpload" in u:
        assert json.loads(req.content)["initializeUploadRequest"]["owner"] == "urn:li:person:1"
        return J({"value": {"video": "urn:li:video:9", "uploadInstructions": [{"uploadUrl": "https://li-upload/1", "firstByte": 0, "lastByte": 4}]}})
    if "finalizeUpload" in u:
        return httpx.Response(200)
    if "rest/posts" in u:
        return httpx.Response(201, headers={"x-restli-id": "urn:li:share:5"})
    if "media/upload/initialize" in u:
        return J({"data": {"id": "m1"}})
    if "/append" in u:
        return httpx.Response(204)
    if "/finalize" in u:
        return J({"data": {"id": "m1"}})
    if "api.x.com/2/tweets" in u:
        return J({"data": {"id": "t1"}})
    if "video_reels" in u:
        return J({"video_id": "v1", "upload_url": "https://rupload.facebook.com/x"} if b"start" in req.content else {"success": True})
    if "threads_publish" in u:
        return J({"id": "th2"})
    if "graph.threads.net" in u and req.method == "POST":
        return J({"id": "box1"})
    if "graph.threads.net" in u:
        return J({"status": "FINISHED"})
    if "createSession" in u:
        return J({"accessJwt": "jwt", "did": "did:plc:me", "didDoc": {"service": [{"serviceEndpoint": "https://pds.example"}]}})
    if "getServiceAuth" in u:
        return J({"token": "svc"})
    if "uploadVideo" in u:
        return J({"jobId": "j1", "state": "JOB_STATE_COMPLETED", "blob": {"ref": "b"}})
    if "createRecord" in u:
        return J({"uri": "at://did:plc:me/app.bsky.feed.post/abc"})
    return httpx.Response(404, text="unexpected " + u)


@pytest.fixture()
def env(tmp_path, monkeypatch):
    from app.core import store
    from app.main import app

    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    monkeypatch.setattr(settings, "public_url", "https://me.example")
    monkeypatch.setattr(social, "client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    job = store.create("upload:x.mp4", JobOptions())
    (store.job_dir(job.id) / "clips").mkdir(parents=True)
    (store.job_dir(job.id) / "clips" / "clip_0.mp4").write_bytes(b"video")
    store.update(job, status=JobStatus.done, clips=[ClipOut(index=0, start=0, end=5, score=1, text="t", title="Hi", hashtags=["#a"])])
    return TestClient(app), job


ACCS = {"tiktok": {"token": "t"}, "linkedin": {"token": "t", "author": "urn:li:person:1"}, "x": {"token": "t"},
        "facebook": {"token": "t", "page_id": "123"}, "threads": {"token": "t", "user_id": "u1"},
        "bluesky": {"handle": "me.bsky.social", "app_password": "pw"}, "pinterest": {"token": "t", "board_id": "b9"}}
LINKS = {"tiktok": "tiktok:p1", "linkedin": "https://www.linkedin.com/feed/update/urn:li:share:5", "x": "https://x.com/i/status/t1",
         "facebook": "https://www.facebook.com/reel/v1", "threads": "threads:th2", "bluesky": "https://bsky.app/profile/me.bsky.social/post/abc",
         "pinterest": "https://www.pinterest.com/pin/pin7/"}


@pytest.mark.parametrize("platform", list(ACCS))
def test_post_each_platform(env, platform):
    c, job = env
    assert c.post(f"/jobs/{job.id}/clips/0/post/{platform}").status_code == 409  # not connected
    assert c.post(f"/accounts/{platform}", json={"name": "brand", "fields": ACCS[platform]}).status_code == 201
    r = c.post(f"/jobs/{job.id}/clips/0/post/{platform}")
    assert r.status_code == 200, r.text
    assert r.json()["clips"][0]["social_urls"][platform] == LINKS[platform]


def test_several_accounts_and_no_secrets_listed(env):
    c, _ = env
    c.post("/accounts/x", json={"name": "personal", "fields": {"token": "SECRET-A"}})
    c.post("/accounts/x", json={"name": "brand", "fields": {"token": "b"}})
    assert c.get("/accounts/x").json() == ["brand", "personal"]
    listing = c.get("/accounts").json()
    assert listing["x"] == ["brand", "personal"] and "SECRET-A" not in json.dumps({k: v for k, v in listing.items() if k != "_fields"})
    assert social.account("x", "personal")["token"] == "SECRET-A"
    assert c.post("/accounts/linkedin", json={"fields": {"token": "t"}}).status_code == 422  # author missing
    c.delete("/accounts/x/brand")
    assert c.get("/accounts/x").json() == ["personal"]


def test_pinterest_needs_board_and_reports_failed_processing(env, monkeypatch, tmp_path):
    with pytest.raises(social.SocialError, match="board_id"):
        social.save_account("pinterest", "main", {"token": "t"})

    def failing(req: httpx.Request) -> httpx.Response:
        u = str(req.url)
        if "/v5/media/" in u:
            return httpx.Response(200, json={"status": "failed"})
        if "/v5/media" in u:
            return httpx.Response(200, json={"media_id": "m", "upload_url": "https://s3.example/", "upload_parameters": {}})
        return httpx.Response(204)

    monkeypatch.setattr(social, "client", lambda: httpx.Client(transport=httpx.MockTransport(failing)))
    clip = tmp_path / "c.mp4"
    clip.write_bytes(b"v")
    with pytest.raises(social.SocialError, match="could not process"):
        social.pinterest(clip, "Title\nmore", {"token": "t", "board_id": "b"})


def test_pinterest_gives_up_when_still_processing(monkeypatch, tmp_path):
    def slow(req: httpx.Request) -> httpx.Response:
        u = str(req.url)
        if "/v5/media/" in u:
            return httpx.Response(200, json={"status": "in_progress"})
        if "/v5/media" in u:
            return httpx.Response(200, json={"media_id": "m", "upload_url": "https://s3.example/"})
        return httpx.Response(204)

    monkeypatch.setattr(social, "client", lambda: httpx.Client(transport=httpx.MockTransport(slow)))
    clip = tmp_path / "c.mp4"
    clip.write_bytes(b"v")
    with pytest.raises(social.SocialError, match="still processing"):
        social.pinterest(clip, "Title", {"token": "t", "board_id": "b"}, poll=0)


def test_pinterest_is_a_schedulable_platform(env):
    client, _ = env
    assert "pinterest" in client.get("/schedule/platforms").json()
    assert client.get("/accounts").json()["_fields"]["pinterest"] == ["token", "board_id"]
