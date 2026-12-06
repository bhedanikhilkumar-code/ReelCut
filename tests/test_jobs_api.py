import shutil
import subprocess
import time

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.services import transcriber
from app.services.transcriber import Segment, Transcript, Word


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    monkeypatch.setattr(settings, "llm_base_url", None)

    def fake_transcribe(path, language="auto", model_size="small"):
        segs = []
        for i in range(6):
            words = [Word(i * 2 + k * 0.5, i * 2 + k * 0.5 + 0.4, f"shabd{k}") for k in range(4)]
            text = "Sabse badi galti kya hai?" if i == 2 else "normal baat"
            segs.append(Segment(i * 2.0, i * 2.0 + 2, text, words))
        return Transcript("hi", 12.0, segs)

    monkeypatch.setattr("app.pipeline.transcribe", fake_transcribe)
    from app.main import create_app

    return TestClient(create_app())


def test_rejects_bad_url(client):
    assert client.post("/jobs", json={"url": "https://vimeo.com/1"}).status_code == 422


def test_rejects_bad_upload_type(client):
    res = client.post("/jobs/upload", files={"file": ("a.txt", b"hi")})
    assert res.status_code == 422


def test_bad_options_422(client):
    res = client.post("/jobs/upload", files={"file": ("a.mp4", b"x")}, data={"options": '{"max_len": 3}'})
    assert res.status_code == 422


def test_unknown_job_404(client):
    assert client.get("/jobs/nope").status_code == 404


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_upload_review_and_render(client, tmp_path):
    src = tmp_path / "in.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=10:duration=12",
         "-f", "lavfi", "-i", "sine=frequency=300:duration=12", "-shortest", str(src)],
        check=True,
    )
    opts = '{"clips": 1, "min_len": 5, "max_len": 10, "review": true, "aspect": "1:1"}'
    res = client.post("/jobs/upload", files={"file": ("talk.mp4", src.read_bytes())}, data={"options": opts})
    assert res.status_code == 202
    job_id = res.json()["id"]

    job = client.get(f"/jobs/{job_id}").json()
    assert job["status"] == "awaiting_review", job
    assert len(job["clips"]) == 1 and job["method"] == "heuristic"

    res = client.post(f"/jobs/{job_id}/render", json={"clips": [{"start": 2, "end": 8, "title": "Meri clip"}]})
    assert res.status_code == 202
    job = client.get(f"/jobs/{job_id}").json()
    assert job["status"] == "done", job
    assert job["clips"][0]["title"] == "Meri clip"

    video = client.get(job["clips"][0]["video_url"])
    assert video.status_code == 200 and len(video.content) > 1000
    assert client.get(job["clips"][0]["srt_url"]).text.startswith("1\n")
