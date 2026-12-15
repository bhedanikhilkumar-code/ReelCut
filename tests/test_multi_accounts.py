"""Pro F4: several named accounts for YouTube and Instagram."""
import json

import pytest
from fastapi.testclient import TestClient

from app.core import store
from app.core.config import settings
from app.core.models import ClipOut, JobOptions, JobStatus
from app.services import instagram, posting, publisher


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    monkeypatch.setattr(settings, "public_url", None)
    publisher._pending.clear()
    from app.main import create_app

    return TestClient(create_app())


def _ig(name: str | None, user: str) -> None:
    path = instagram.account_path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"token": "T" + user, "ig_user_id": "1", "username": user, "mode": "facebook"}))


def _yt(name: str | None) -> None:
    path = publisher.token_path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"token": "t"}')


def _done_job():
    job = store.create("upload:x.mp4", JobOptions())
    clips = store.job_dir(job.id) / "clips"
    clips.mkdir()
    (clips / "clip_0.mp4").write_bytes(b"0")
    return store.update(job, status=JobStatus.done,
                        clips=[ClipOut(index=0, start=0, end=30, score=1, text="t", title="Hook", hashtags=["#a"])])


@pytest.mark.parametrize("mod", [publisher, instagram])
def test_slug_keeps_files_inside_storage(mod):
    assert mod.account_slug(None) == mod.account_slug("") == mod.account_slug("Main") == "main"
    assert mod.account_slug("../../etc/passwd") == "etc_passwd"
    assert mod.account_slug("My channel 2") == "My_channel_2"


def test_youtube_accounts_listed_main_first(client):
    assert publisher.accounts() == []
    _yt(None)
    _yt("gaming")
    _yt("cooking")
    assert publisher.accounts() == ["main", "cooking", "gaming"]
    assert client.get("/youtube/status").json()["accounts"] == ["main", "cooking", "gaming"]
    assert client.get("/accounts/youtube").json() == ["main", "cooking", "gaming"]
    assert client.get("/accounts").json()["youtube"] == ["main", "cooking", "gaming"]
    assert client.delete("/accounts/youtube/gaming").json() == ["main", "cooking"]
    client.post("/youtube/disconnect?account=cooking")
    assert publisher.accounts() == ["main"]


def test_youtube_connect_named_account_saves_its_own_token(client):
    class Creds:
        def to_json(self):
            return '{"token": "second"}'

    class Flow:
        credentials = Creds()

        def fetch_token(self, code):
            pass

    publisher._pending["s2"] = (Flow(), "gaming")
    assert client.get("/youtube/callback?state=s2&code=c", follow_redirects=False).status_code in (302, 307)
    assert publisher.token_path("gaming").read_text() == '{"token": "second"}'
    assert not publisher.token_path().exists()


def test_youtube_connect_passes_account_into_pending(client, monkeypatch):
    seen = {}
    monkeypatch.setattr(publisher, "start_auth", lambda uri, account=None: seen.setdefault("a", account) or "https://x")
    client.get("/youtube/connect?account=gaming", follow_redirects=False)
    assert seen["a"] == "gaming"


def test_youtube_post_uses_named_account(client, monkeypatch):
    _yt(None)
    _yt("gaming")
    used = {}

    def fake_upload(*a, account=None, **k):
        used["account"] = account
        return publisher.PublishResult("v", "https://youtube.com/shorts/v")

    monkeypatch.setattr(publisher, "upload_short", fake_upload)
    job = _done_job()
    assert client.post(f"/jobs/{job.id}/clips/0/post/youtube?account=gaming").status_code == 200
    assert used["account"] == "gaming"
    res = client.post(f"/jobs/{job.id}/clips/0/post/youtube?account=nope")
    assert res.status_code == 422 and "No YouTube account called nope" in res.json()["detail"]


def test_youtube_unknown_account_errors():
    with pytest.raises(publisher.PublishError, match="No YouTube account called x"):
        publisher.credentials(account="x")
    with pytest.raises(publisher.PublishError, match="not connected"):
        publisher.credentials()


def test_instagram_accounts_and_connect_by_name(client, monkeypatch):
    _ig(None, "first")
    calls = {}

    def fake_connect(token, app_id=None, app_secret=None, http=None, name=None):
        calls.update(token=token, name=name)
        _ig(name, "second")

    monkeypatch.setattr(instagram, "connect", fake_connect)
    res = client.post("/accounts/instagram", json={"name": "brand", "fields": {"token": "EAA"}})
    assert res.status_code == 201 and res.json() == ["main", "brand"]
    assert calls == {"token": "EAA", "name": "brand"}
    assert instagram.load_account("brand").username == "second"
    assert client.get("/instagram/status").json()["accounts"] == ["main", "brand"]
    assert client.get("/accounts").json()["_fields"]["instagram"] == ["token"]
    assert client.delete("/accounts/instagram/brand").json() == ["main"]


def test_instagram_connect_route_takes_name(client, monkeypatch):
    seen = {}
    monkeypatch.setattr(instagram, "connect", lambda *a, **k: seen.update(k))
    client.post("/instagram/connect", json={"token": "EAA", "name": "brand"})
    assert seen["name"] == "brand"


def test_instagram_bad_token_is_422(client, monkeypatch):
    def boom(*a, **k):
        raise instagram.InstagramError("Instagram said: bad token")

    monkeypatch.setattr(instagram, "connect", boom)
    assert client.post("/accounts/instagram", json={"name": "b", "fields": {"token": "x"}}).status_code == 422


def test_youtube_cannot_be_added_with_fields(client):
    assert client.post("/accounts/youtube", json={"name": "b", "fields": {}}).status_code == 422


def test_instagram_post_uses_named_account(client, monkeypatch):
    _ig(None, "first")
    _ig("brand", "second")
    used = {}

    def fake_publish(video, caption, share, public, account=None, **k):
        used["account"] = account
        return "https://www.instagram.com/reel/z/"

    monkeypatch.setattr(instagram, "publish_reel", fake_publish)
    job = _done_job()
    posting.post(job, 0, "instagram", "brand")
    assert used["account"] == "brand"
    with pytest.raises(posting.PostError, match="No Instagram account called ghost"):
        posting.post(job, 0, "instagram", "ghost")


def test_publish_reel_unknown_account(tmp_path, client):
    f = tmp_path / "c.mp4"
    f.write_bytes(b"0")
    with pytest.raises(instagram.InstagramError, match="No Instagram account called z"):
        instagram.publish_reel(f, "cap", account="z")
