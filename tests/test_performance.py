"""Performance: one shared Whisper model, a cap on concurrent jobs, and no double encoding of uploads."""
import json
import shutil
import subprocess
import sys
import threading
import time
import types

import pytest

from app import pipeline
from app.core import slots, store
from app.core.config import settings
from app.core.models import JobOptions
from app.services import proc, transcriber

HAS_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


@pytest.fixture(autouse=True)
def storage(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    return tmp_path


def test_whisper_model_loads_once_for_parallel_jobs(monkeypatch):
    loads = []

    class SlowModel:
        def __init__(self, size, **kw):
            loads.append(size)
            time.sleep(0.2)

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=SlowModel))
    transcriber._cached_model.cache_clear()
    try:
        got = []
        threads = [threading.Thread(target=lambda: got.append(transcriber._load_model("tiny"))) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert loads == ["tiny"] and len(got) == 4 and all(m is got[0] for m in got)
        assert transcriber._load_model("tiny") is got[0]  # the next job reuses it too
    finally:
        transcriber._cached_model.cache_clear()


def test_no_cap_by_default():
    assert settings.max_jobs == 0
    job = store.create("upload:a.mp4", JobOptions())
    with slots.job_slot(job), slots.job_slot(job):  # never blocks
        pass


def test_cap_makes_second_job_wait(monkeypatch):
    monkeypatch.setattr(settings, "max_jobs", 1)
    first, second = store.create("upload:a.mp4", JobOptions()), store.create("upload:b.mp4", JobOptions())
    order, release = [], threading.Event()

    def hold():
        with slots.job_slot(first):
            order.append("first in")
            release.wait(5)
        order.append("first out")

    def wait():
        with slots.job_slot(second):
            order.append("second in")

    t1 = threading.Thread(target=hold)
    t1.start()
    while not order:
        time.sleep(0.01)
    t2 = threading.Thread(target=wait)
    t2.start()
    for _ in range(200):
        if store.get(second.id).message == slots.WAITING:
            break
        time.sleep(0.01)
    assert store.get(second.id).message == slots.WAITING and order == ["first in"]
    release.set()
    t1.join(5)
    t2.join(5)
    assert order == ["first in", "first out", "second in"]


def test_cap_change_takes_effect(monkeypatch):
    monkeypatch.setattr(settings, "max_jobs", 1)
    a = slots._semaphore()
    monkeypatch.setattr(settings, "max_jobs", 2)
    b = slots._semaphore()
    assert a is not b and b is slots._semaphore()


def test_pipeline_run_uses_a_slot(monkeypatch):
    seen = []
    monkeypatch.setattr(pipeline, "_run", lambda job: seen.append(slots._semaphore()._value) or job)
    monkeypatch.setattr(settings, "max_jobs", 3)
    pipeline.run(store.create("upload:a.mp4", JobOptions()))
    assert seen == [2]  # one of three slots taken while the job runs
    assert slots._semaphore()._value == 3  # and given back afterwards


def _make(path, vcodec, acodec):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25:duration=2",
                    "-f", "lavfi", "-i", "sine=duration=2", "-c:v", vcodec, "-c:a", acodec, "-shortest", str(path)], check=True)


def _codecs(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return [s["codec_name"] for s in json.loads(out)["streams"]]


@pytest.mark.skipif(not HAS_FFMPEG, reason="needs ffmpeg")
def test_upload_rewrapped_without_reencode(tmp_path, monkeypatch):
    raw = tmp_path / "talk.mkv"
    _make(raw, "libx264", "aac")
    cmds = []
    real = proc.run
    monkeypatch.setattr(proc, "run", lambda cmd, **kw: cmds.append(cmd) or real(cmd, **kw))
    job = store.create("upload:talk.mkv", JobOptions())
    with raw.open("rb") as fh:
        src = pipeline.save_upload(job, fh, "talk.mkv")
    assert len(cmds) == 1 and "copy" in cmds[0] and "libx264" not in cmds[0]
    assert _codecs(src) == ["h264", "aac"]


@pytest.mark.skipif(not HAS_FFMPEG, reason="needs ffmpeg")
def test_upload_encoded_when_rewrap_impossible(tmp_path, monkeypatch):
    raw = tmp_path / "old.avi"
    _make(raw, "mpeg4", "pcm_s16le")
    real = proc.run

    def no_rewrap(cmd, **kw):  # stands in for codecs MP4 cannot hold (they differ between FFmpeg builds)
        if "copy" in cmd:
            out = cmd[-1]
            open(out, "wb").close()  # a failed mux can leave an empty file behind
            return subprocess.CompletedProcess(cmd, 1, "", "codec not currently supported in container")
        return real(cmd, **kw)

    monkeypatch.setattr(proc, "run", no_rewrap)
    job = store.create("upload:old.avi", JobOptions())
    with raw.open("rb") as fh:
        src = pipeline.save_upload(job, fh, "old.avi")
    assert _codecs(src) == ["h264", "aac"] and not (store.job_dir(job.id) / "upload.avi").exists()
