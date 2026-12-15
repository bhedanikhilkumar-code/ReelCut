"""Job failure handling, temp file cleanup and recovery after a restart."""
import pytest

from app import pipeline
from app.core import store
from app.core.config import settings
from app.core.models import JobOptions, JobStatus


@pytest.fixture(autouse=True)
def storage(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    monkeypatch.setattr(store, "_jobs", {})
    return tmp_path


def test_failed_job_cleans_partial_downloads_but_keeps_results(storage, monkeypatch):
    job = store.create("https://example.com/v.mp4", JobOptions())
    d = store.job_dir(job.id)
    for name in ("source.mp4.part", "source.f137.mp4", "source.temp.mp4", "x.ytdl", "upload.mkv"):
        (d / name).write_bytes(b"x")
    (d / "transcript.json").write_text("{}")
    (d / "source.mp4").write_bytes(b"keep")

    def boom(j):
        raise RuntimeError("network went away")

    monkeypatch.setattr(pipeline, "analyse", boom)
    out = pipeline.run(job)
    assert out.status == JobStatus.failed and out.error == "network went away" and out.message == "Failed"
    left = sorted(p.name for p in d.iterdir())
    assert left == ["job.json", "source.mp4", "transcript.json"]


def test_failure_without_message_still_says_something(monkeypatch):
    job = store.create("https://example.com/v.mp4", JobOptions())

    def boom(j):
        raise KeyError()

    monkeypatch.setattr(pipeline, "analyse", boom)
    assert pipeline.run(job).error  # never an empty error for the UI


def test_render_failure_marks_job_failed(monkeypatch):
    job = store.create("https://example.com/v.mp4", JobOptions())

    def boom(j, spans=None):
        raise FileNotFoundError("Music track not found: x.mp3")

    monkeypatch.setattr(pipeline, "render", boom)
    out = pipeline.run_render(job, None)
    assert out.status == JobStatus.failed and "Music track" in out.error


def test_reselect_failure_marks_job_failed():
    job = store.create("https://example.com/v.mp4", JobOptions())  # no transcript on disk
    out = pipeline.reselect(job)
    assert out.status == JobStatus.failed and out.error


def test_jobs_cut_off_by_a_restart_are_marked_failed(storage):
    running = store.create("https://example.com/a.mp4", JobOptions())
    store.update(running, status=JobStatus.rendering, progress=80)
    done = store.create("https://example.com/b.mp4", JobOptions())
    store.update(done, status=JobStatus.done)
    review = store.create("https://example.com/c.mp4", JobOptions())
    store.update(review, status=JobStatus.awaiting_review)
    (storage / "broken").mkdir()
    (storage / "broken" / "job.json").write_text("not json")
    store._jobs.clear()  # like a fresh start

    assert store.recover_interrupted() == 1
    assert store.get(running.id).status == JobStatus.failed
    assert "closed" in store.get(running.id).error
    assert store.get(done.id).status == JobStatus.done
    assert store.get(review.id).status == JobStatus.awaiting_review


def test_missing_whisper_model_has_a_clear_message(monkeypatch):
    import sys
    import types

    from app.services import transcriber

    class Boom:
        def __init__(self, *a, **k):
            raise OSError("connection refused")

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=Boom))
    transcriber._cached_model.cache_clear()
    try:
        with pytest.raises(transcriber.ModelError, match="internet connection"):
            transcriber._load_model("tiny")
    finally:
        transcriber._cached_model.cache_clear()


def test_webhook_failure_log_hides_the_url(monkeypatch, caplog):
    import httpx

    from app.services import webhooks

    def fail(*a, **k):
        raise httpx.ConnectError("boom")

    monkeypatch.setattr(webhooks.httpx, "post", fail)
    job = store.create("https://example.com/v.mp4", JobOptions(webhook_url="https://hooks.example.com/abc/SECRET123"))
    with caplog.at_level("WARNING"):
        assert webhooks.notify(job, "job.done") is False
    assert "SECRET123" not in caplog.text and "hooks.example.com" in caplog.text
