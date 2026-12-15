"""End-to-end smoke test: a synthetic FFmpeg video goes through the real pipeline (download skipped, Whisper
mocked) and comes out as a vertical MP4 checked with ffprobe. Needs ffmpeg/ffprobe on PATH (CI installs them
on Ubuntu; the Windows job skips tests with "render" in the name)."""
import json
import shutil
import subprocess

import pytest

from app import pipeline
from app.core import store
from app.core.config import settings
from app.core.models import JobOptions, JobStatus
from app.services import transcriber
from app.services.transcriber import Segment, Transcript, Word

pytestmark = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")

LINES = [
    "why is this the biggest secret nobody tells you about learning faster",
    "here are three steps that work every single time you try them",
    "step one is simple you just write down what you learned today",
    "and the last step is the one most people never do so remember it",
]


def fake_transcript(duration: float = 30.0) -> Transcript:
    segs, t = [], 1.0
    for line in LINES:
        words, w_t = [], t
        for w in line.split():
            words.append(Word(round(w_t, 2), round(w_t + 0.35, 2), w))
            w_t += 0.4
        segs.append(Segment(t, round(w_t, 2), line, words))
        t = round(w_t + 1.5, 2)
    return Transcript("en", duration, segs)


def synthetic_video(path, seconds: int = 30) -> None:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error",
                    "-f", "lavfi", "-i", f"testsrc=size=1280x720:rate=25:duration={seconds}",
                    "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={seconds}",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(path)],
                   check=True)


def probe(path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height",
                          "-show_entries", "format=duration,size", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


@pytest.fixture
def job(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    monkeypatch.setattr(settings, "llm_api_key", None)
    monkeypatch.setattr(settings, "llm_base_url", None)
    calls = []

    def fake_transcribe(wav, **kw):
        assert wav.exists() and wav.stat().st_size > 44  # the real audio extraction ran
        calls.append(kw)
        return fake_transcript()

    monkeypatch.setattr(pipeline, "transcribe", fake_transcribe)
    monkeypatch.setattr(transcriber, "_load_model", lambda *a: pytest.fail("Whisper must not load in the smoke test"))
    j = store.create("upload:synthetic.mp4", JobOptions(clips=1, min_len=10, max_len=20, hook_title=True))
    synthetic_video(store.job_dir(j.id) / "source.mp4")
    return j


def test_e2e_render_vertical_short(job):
    done = pipeline.run(job)
    assert done.status == JobStatus.done, done.error
    assert len(done.clips) == 1
    clip = done.clips[0]
    out = store.job_dir(job.id) / "clips" / "clip_0.mp4"
    info = probe(out)
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    audio = [s for s in info["streams"] if s["codec_type"] == "audio"]
    assert (video["codec_name"], video["width"], video["height"]) == ("h264", 1080, 1920)
    assert audio and audio[0]["codec_name"] == "aac"
    assert float(info["format"]["duration"]) == pytest.approx(clip.end - clip.start, abs=0.5)
    assert 10 <= clip.end - clip.start <= 20
    assert 20_000 < int(info["format"]["size"]) < 20_000_000
    assert (store.job_dir(job.id) / "clips" / "clip_0.srt").read_text(encoding="utf-8").startswith("1\n")
    assert clip.video_url == f"/jobs/{job.id}/clips/0/video"


def test_e2e_render_square_aspect(job):
    job.options.aspect = "1:1"
    store.save(job)
    done = pipeline.run(job)
    assert done.status == JobStatus.done, done.error
    video = next(s for s in probe(store.job_dir(job.id) / "clips" / "clip_0.mp4")["streams"] if s["codec_type"] == "video")
    assert (video["width"], video["height"]) == (1080, 1080)
