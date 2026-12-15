import pytest
from fastapi.testclient import TestClient

from app.core import store
from app.core.config import settings
from app.core.models import ClipOut, JobOptions, JobStatus
from app.services import publisher


def test_shorts_body_adds_tag_and_limits():
    body = publisher.shorts_body("x" * 120, "desc", ["#shorts", "#hindi"], "unlisted", "hi")
    assert len(body["snippet"]["title"]) <= 100 and body["snippet"]["title"].endswith("#Shorts")
    assert body["snippet"]["tags"] == ["shorts", "hindi"]
    assert body["snippet"]["defaultAudioLanguage"] == "hi"
    assert body["status"]["privacyStatus"] == "unlisted"


class FakeRequest:
    def next_chunk(self):
        return None, {"id": "abc123"}


class FakeVideos:
    def insert(self, part, body, media_body):
        self.body = body
        return FakeRequest()


class FakeYT:
    def __init__(self):
        self.v = FakeVideos()

    def videos(self):
        return self.v


def test_upload_short_with_fake_service(tmp_path):
    clip = tmp_path / "c.mp4"
    clip.write_bytes(b"0" * 100)
    yt = FakeYT()
    res = publisher.upload_short(clip, "Paisa kaise bachaye", "tips", ["#money"], service=yt)
    assert res.url == "https://youtube.com/shorts/abc123"
    assert "#Shorts" in yt.v.body["snippet"]["title"]


def test_upload_missing_file(tmp_path):
    with pytest.raises(publisher.PublishError):
        publisher.upload_short(tmp_path / "nope.mp4", "t", "d", [], service=FakeYT())


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    from app.main import create_app

    return TestClient(create_app())


def _done_job():
    job = store.create("upload:x.mp4", JobOptions())
    clips_dir = store.job_dir(job.id) / "clips"
    clips_dir.mkdir()
    (clips_dir / "clip_0.mp4").write_bytes(b"0")
    return store.update(job, status=JobStatus.done, clips=[ClipOut(index=0, start=0, end=30, score=1, text="t",
                                                                   title="Hook", hashtags=["#shorts"])])


def test_publish_requires_connection(client):
    job = _done_job()
    assert client.post(f"/jobs/{job.id}/clips/0/publish", json={}).status_code == 409


def test_publish_endpoint(client, monkeypatch):
    job = _done_job()
    monkeypatch.setattr(publisher, "is_authorized", lambda *a: True)
    monkeypatch.setattr(publisher, "upload_short",
                        lambda *a, **k: publisher.PublishResult("xyz", "https://youtube.com/shorts/xyz"))
    res = client.post(f"/jobs/{job.id}/clips/0/publish", json={"privacy": "unlisted"})
    assert res.status_code == 200
    assert res.json()["clips"][0]["youtube_url"] == "https://youtube.com/shorts/xyz"
