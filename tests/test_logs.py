import json
import logging

import pytest

from app.core import logs
from app.core.config import settings


@pytest.fixture
def stream(monkeypatch):
    import io

    buf = io.StringIO()
    logger = logs.setup(level="INFO", fmt="text")
    handler = next(h for h in logger.handlers if h.get_name() == logs.HANDLER_NAME)
    monkeypatch.setattr(handler, "stream", buf)
    yield buf
    logs.setup(level=settings.log_level, fmt=settings.log_format)


def test_text_lines_carry_the_job_id_and_hide_secrets(stream):
    log = logging.getLogger("app.test")
    with logs.job_context("abc123def456"):
        log.info("posting to https://x.test/?access_token=TOPSECRET")
    log.info("outside")
    lines = stream.getvalue().splitlines()
    assert "job=abc123def456" in lines[0] and "TOPSECRET" not in lines[0]
    assert "job=-" in lines[1]


def test_json_format(stream):
    logs.setup(level="INFO", fmt="json")
    with logs.job_context("j1"):
        logging.getLogger("app.test").warning("hello")
    rec = json.loads(stream.getvalue().splitlines()[-1])
    assert rec["job"] == "j1" and rec["message"] == "hello" and rec["level"] == "WARNING"


def test_setup_is_idempotent():
    logs.setup()
    logs.setup()
    named = [h for h in logging.getLogger("app").handlers if h.get_name() == logs.HANDLER_NAME]
    assert len(named) == 1


def test_pipeline_logs_with_job_id(stream, tmp_path, monkeypatch):
    from app import pipeline
    from app.core import store
    from app.core.models import JobOptions

    monkeypatch.setattr(settings, "storage_dir", tmp_path)

    def boom(job):
        raise RuntimeError("nope")

    monkeypatch.setattr(pipeline, "analyse", boom)
    job = store.create("https://example.com/v.mp4", JobOptions())
    pipeline.run(job)
    text = stream.getvalue()
    assert f"job={job.id}" in text and "Job for job" in text
