"""Error paths and small routes of the jobs API that the end-to-end tests do not reach."""
import pytest
from fastapi.testclient import TestClient

from app.core import store
from app.core.config import settings
from app.core.models import ClipOut, JobOptions, JobStatus
from app.services import downloader, publisher


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    monkeypatch.setattr(settings, "llm_base_url", None)
    monkeypatch.setattr(settings, "pexels_key", None)
    monkeypatch.setattr(store, "_jobs", {})
    monkeypatch.setattr("app.pipeline.run", lambda job: job)
    monkeypatch.setattr("app.pipeline.run_render", lambda job, spans: job)
    monkeypatch.setattr("app.pipeline.reselect", lambda job: job)
    from app.main import create_app

    return TestClient(create_app())


def _job(status=JobStatus.done, clips=1, rendered=False):
    job = store.create("https://example.com/v.mp4", JobOptions())
    job.clips = [ClipOut(index=i, start=i * 10.0, end=i * 10.0 + 8, score=1, text="hello world", title=f"C{i}")
                 for i in range(clips)]
    store.update(job, status=status)
    if rendered:
        d = store.job_dir(job.id) / "clips"
        d.mkdir(parents=True, exist_ok=True)
        for i in range(clips):
            (d / f"clip_{i}.mp4").write_bytes(b"video")
    return job


def test_playlist_errors(client, monkeypatch):
    assert client.post("/jobs/playlist", json={"url": "https://youtu.be/abcdefgh"}).status_code == 422
    url = "https://www.youtube.com/playlist?list=PL1234567890ab"

    def fail(u, n):
        raise downloader.DownloadError("private playlist")

    monkeypatch.setattr(downloader, "list_playlist", fail)
    res = client.post("/jobs/playlist", json={"url": url})
    assert res.status_code == 502 and "private" in res.json()["detail"]
    monkeypatch.setattr(downloader, "list_playlist", lambda u, n: [])
    assert client.post("/jobs/playlist", json={"url": url}).status_code == 404


def test_zip_export_and_transcript_need_results(client):
    job = _job(clips=0)
    assert client.get(f"/jobs/{job.id}/zip").status_code == 404
    assert client.get(f"/jobs/{job.id}/export.edl").status_code == 404
    assert client.get(f"/jobs/{job.id}/export.mov").status_code == 404
    assert client.get(f"/jobs/{job.id}/transcript").status_code == 404


def test_reselect_guards(client):
    busy = _job(status=JobStatus.rendering)
    assert client.post(f"/jobs/{busy.id}/reselect", json={}).status_code == 409
    job = _job()
    assert client.post(f"/jobs/{job.id}/reselect", json={}).status_code == 409  # no transcript
    (store.job_dir(job.id) / "transcript.json").write_text('{"language":"en","duration":1,"segments":[]}')
    assert client.post(f"/jobs/{job.id}/reselect", json={"clip_type": "nonsense"}).status_code == 422
    res = client.post(f"/jobs/{job.id}/reselect", json={"clip_prompt": "", "clips": 2})
    assert res.status_code == 202 and res.json()["options"]["clip_prompt"] is None


def test_edit_guards(client):
    busy = _job(status=JobStatus.downloading)
    assert client.post(f"/jobs/{busy.id}/edit", json={"instruction": "make it square"}).status_code == 409
    job = _job()
    res = client.post(f"/jobs/{job.id}/edit", json={"instruction": "qwerty asdf"})
    assert res.status_code == 422 and "could not" in res.json()["detail"]


def test_render_guards(client):
    busy = _job(status=JobStatus.transcribing)
    assert client.post(f"/jobs/{busy.id}/render", json={}).status_code == 409
    job = _job()
    assert client.post(f"/jobs/{job.id}/render", json={"clips": [{"start": 5, "end": 5}]}).status_code == 422
    assert client.post(f"/jobs/{job.id}/render", json={"clips": [{"start": 1, "end": 5}]}).status_code == 202


def test_clip_files_and_share_guards(client):
    job = _job(clips=1)
    assert client.get(f"/jobs/{job.id}/clips/0/video").status_code == 404  # not rendered
    assert client.post(f"/jobs/{job.id}/clips/5/share").status_code == 404
    rendered = _job(clips=1, rendered=True)
    res = client.post(f"/jobs/{rendered.id}/clips/0/share")
    assert res.status_code == 200
    token = res.json()["clips"][0]["share_url"].rsplit("/", 1)[1]
    assert client.get(f"/share/{token}").status_code == 200
    assert client.get(f"/share/{token}/embed").status_code == 200
    video = client.get(f"/share/{token}/video?download=1")
    assert video.status_code == 200 and "attachment" in video.headers["content-disposition"]
    assert client.delete(f"/share/{token}").json() == {"revoked": token}
    assert client.get(f"/share/{token}").status_code == 404


def test_share_link_to_a_removed_clip(client):
    from app.services import sharing

    job = _job(clips=1)
    token = sharing.create(job.id, 3)
    assert client.get(f"/share/{token}").status_code == 404


def test_stats_drive_and_trends_report_publisher_errors(client, monkeypatch):
    job = _job(clips=1, rendered=True)

    def fail(*a, **k):
        raise publisher.PublishError("YouTube is not connected")

    monkeypatch.setattr(publisher, "video_stats", fail)
    monkeypatch.setattr(publisher, "drive_upload", fail)
    monkeypatch.setattr(publisher, "trending", fail)
    assert client.get(f"/jobs/{job.id}/stats").status_code == 409
    assert client.post(f"/jobs/{job.id}/clips/0/drive").status_code == 409
    assert client.get("/jobs/trends/youtube?region=in").status_code == 409


def test_post_clip_errors(client, monkeypatch):
    from app.services import posting

    job = _job(clips=1, rendered=True)
    assert client.post(f"/jobs/{job.id}/clips/9/post/youtube").status_code == 404

    def not_connected(*a, **k):
        raise posting.PostError("tiktok is not connected")

    monkeypatch.setattr(posting, "post", not_connected)
    res = client.post(f"/jobs/{job.id}/clips/0/post/tiktok")
    assert res.status_code == 409 and "Connect" in res.json()["detail"]

    def api_down(*a, **k):
        raise RuntimeError("upstream 500 access_token=SECRETTOKEN")

    monkeypatch.setattr(posting, "post", api_down)
    res = client.post(f"/jobs/{job.id}/clips/0/post/tiktok")
    assert res.status_code == 502 and "SECRETTOKEN" not in res.json()["detail"]

    def yt_down(*a, **k):
        raise publisher.PublishError("quota exceeded")

    monkeypatch.setattr(posting, "post", yt_down)
    assert client.post(f"/jobs/{job.id}/clips/0/publish", json={}).status_code == 502


def test_presets_and_schedule_and_watch_validation(client, monkeypatch):
    assert client.put("/presets/%20%20", json={}).status_code == 422
    assert client.put("/presets/Brand", json={}).status_code == 200
    assert "Brand" in client.get("/presets").json()
    assert client.delete("/presets/Brand").json() == {}

    job = _job(clips=1)
    body = {"job_id": job.id, "n": 4, "platform": "youtube", "when": "2030-01-01T10:00:00+05:30"}
    assert client.post("/schedule", json=body).status_code == 404
    body["n"] = 0
    body["when"] = "2030-01-01T10:00:00"  # no timezone
    assert client.post("/schedule", json=body).status_code == 422

    from app.services import watcher

    def unreadable(url, options, every):
        raise ValueError("Could not read that channel")

    monkeypatch.setattr(watcher, "add", unreadable)
    assert client.post("/watch", json={"url": "https://youtube.com/@x"}).status_code == 422


def test_pexels_key(client):
    assert client.post("/accounts/keys/pexels", json={"key": "  "}).status_code == 422
    assert client.post("/accounts/keys/pexels", json={"key": "abc123"}).status_code == 204
    assert settings.pexels_key == "abc123"
    assert (settings.storage_dir / "pexels.key").read_text() == "abc123"
    assert "abc123" not in client.get("/accounts").text  # keys are never returned
