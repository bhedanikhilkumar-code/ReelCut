import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core import store
from app.core.config import settings
from app.core.models import ClipOut, JobOptions, JobStatus
from app.services import instagram


@pytest.fixture(autouse=True)
def storage(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    monkeypatch.setattr(settings, "public_url", None)
    return tmp_path


def fake_meta(calls):
    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        path = req.url.path
        if path.endswith("/me/accounts"):
            return httpx.Response(200, json={"data": [{"name": "Page"},
                                                      {"name": "P2", "instagram_business_account": {"id": "1784", "username": "nikhil"}}]})
        if path.endswith("/oauth/access_token"):
            return httpx.Response(200, json={"access_token": "LONG"})
        if path.endswith("/me"):
            return httpx.Response(200, json={"user_id": "999", "username": "iguser"})
        if path.endswith("/1784/media") or path.endswith("/999/media"):
            return httpx.Response(200, json={"id": "C1", "uri": "rupload.facebook.com/ig-api-upload/v27.0/C1"})
        if "ig-api-upload" in path:
            return httpx.Response(200, json={"success": True})
        if path.endswith("/C1"):
            return httpx.Response(200, json={"status_code": "FINISHED"})
        if path.endswith("/media_publish"):
            return httpx.Response(200, json={"id": "M1"})
        if path.endswith("/M1"):
            return httpx.Response(200, json={"permalink": "https://www.instagram.com/reel/abc/"})
        return httpx.Response(404, json={"error": {"message": "unexpected " + path}})
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_connect_facebook_token_finds_linked_account_and_exchanges():
    calls = []
    acc = instagram.connect("EAAshort", "appid", "secret", http=fake_meta(calls))
    assert (acc.ig_user_id, acc.username, acc.mode, acc.token) == ("1784", "nikhil", "facebook", "LONG")
    assert instagram.load_account() == acc


def test_connect_without_linked_account():
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"data": []})))
    with pytest.raises(instagram.InstagramError, match="Business/Creator"):
        instagram.connect("EAAx", http=client)


def test_connect_instagram_login_token():
    acc = instagram.connect("IGAAtoken", http=fake_meta([]))
    assert (acc.ig_user_id, acc.mode) == ("999", "instagram")


def test_caption_limits_and_drops_shorts_tag():
    cap = instagram.build_caption("T" * 3000, "", ["#shorts", "hindi"] + [f"#t{i}" for i in range(40)])
    assert len(cap) <= instagram.CAPTION_LIMIT
    assert "#shorts" not in cap and "#hindi" in cap
    assert cap.count("#") == instagram.HASHTAG_LIMIT


def test_publish_reel_resumable_upload(tmp_path):
    calls = []
    http = fake_meta(calls)
    instagram.connect("EAAx", http=http)
    clip = tmp_path / "c.mp4"
    clip.write_bytes(b"x" * 1234)
    link = instagram.publish_reel(clip, "cap", http=http, poll=0)
    assert link == "https://www.instagram.com/reel/abc/"
    upload = next(c for c in calls if "ig-api-upload" in c.url.path)
    assert upload.url.host == "rupload.facebook.com"
    assert upload.headers["file_size"] == "1234" and upload.headers["Authorization"] == "OAuth EAAx"
    create = next(c for c in calls if c.url.path.endswith("/1784/media"))
    assert create.url.params["upload_type"] == "resumable" and create.url.params["media_type"] == "REELS"


def test_instagram_login_needs_public_url(tmp_path):
    instagram.connect("IGAAtoken", http=fake_meta([]))
    clip = tmp_path / "c.mp4"
    clip.write_bytes(b"x")
    with pytest.raises(instagram.InstagramError, match="REELCUT_PUBLIC_URL"):
        instagram.publish_reel(clip, "cap", http=fake_meta([]))


def test_processing_error_is_reported(tmp_path):
    def handler(req):
        if req.url.path.endswith("/C1"):
            return httpx.Response(200, json={"status_code": "ERROR", "status": "Bad aspect ratio"})
        return fake_meta([])._transport.handle_request(req)
    http = httpx.Client(transport=httpx.MockTransport(handler))
    instagram.connect("EAAx", http=http)
    clip = tmp_path / "c.mp4"
    clip.write_bytes(b"x")
    with pytest.raises(instagram.InstagramError, match="Bad aspect ratio"):
        instagram.publish_reel(clip, "cap", http=http, poll=0)


def test_api_routes(monkeypatch):
    from app.main import create_app

    client = TestClient(create_app())
    assert client.get("/instagram/status").json()["connected"] is False
    job = store.create("upload:x.mp4", JobOptions())
    d = store.job_dir(job.id) / "clips"
    d.mkdir()
    (d / "clip_0.mp4").write_bytes(b"0")
    store.update(job, status=JobStatus.done, clips=[ClipOut(index=0, start=0, end=30, score=1, text="t", title="Hook")])
    assert client.post(f"/jobs/{job.id}/clips/0/instagram", json={}).status_code == 409

    monkeypatch.setattr(instagram, "connect", lambda *a, **k: instagram.account_path().write_text(
        json.dumps({"token": "t", "ig_user_id": "1", "username": "nikhil", "mode": "facebook"})))
    assert client.post("/instagram/connect", json={"token": "EAAx"}).json() == {
        "connected": True, "username": "nikhil", "mode": "facebook", "accounts": ["main"]}
    monkeypatch.setattr(instagram, "publish_reel", lambda *a, **k: "https://www.instagram.com/reel/xyz/")
    res = client.post(f"/jobs/{job.id}/clips/0/instagram", json={})
    assert res.json()["clips"][0]["instagram_url"] == "https://www.instagram.com/reel/xyz/"
    assert client.post("/instagram/disconnect").json()["connected"] is False
