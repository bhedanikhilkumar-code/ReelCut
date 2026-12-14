"""One logging setup for ReelCut: consistent format, job id on every line, secrets scrubbed.

REELCUT_LOG_LEVEL (default WARNING, as before) and REELCUT_LOG_FORMAT ("text" or "json").
"""
from __future__ import annotations

import contextvars
import json
import logging
import sys
from collections.abc import Iterator
from contextlib import contextmanager

from app.core.redact import RedactFilter

_job_id: contextvars.ContextVar[str] = contextvars.ContextVar("reelcut_job_id", default="-")
HANDLER_NAME = "reelcut"
TEXT_FORMAT = "%(asctime)s %(levelname)s %(name)s job=%(job_id)s %(message)s"


class JobFilter(logging.Filter):
    """Adds ``record.job_id`` from the current context (``-`` outside a job)."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "job_id"):
            record.job_id = _job_id.get()
        return True


class JsonFormatter(logging.Formatter):
    """One JSON object per line, for log collectors."""

    def format(self, record: logging.LogRecord) -> str:
        out = {
            "time": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "job": getattr(record, "job_id", "-"),
            "message": record.getMessage(),
        }
        if record.exc_info:
            out["exc"] = record.exc_text or self.formatException(record.exc_info)
        return json.dumps(out, ensure_ascii=False)


@contextmanager
def job_context(job_id: str) -> Iterator[None]:
    """Tag every log line written inside the block with ``job_id``."""
    token = _job_id.set(job_id)
    try:
        yield
    finally:
        _job_id.reset(token)


def setup(level: str | None = None, fmt: str | None = None) -> logging.Logger:
    """Configure the ``app`` logger once (safe to call again; later calls update level / format)."""
    from app.core.config import settings

    logger = logging.getLogger("app")
    handler = next((h for h in logger.handlers if h.get_name() == HANDLER_NAME), None)
    if handler is None:
        handler = logging.StreamHandler(sys.stderr)
        handler.set_name(HANDLER_NAME)
        handler.addFilter(JobFilter())
        handler.addFilter(RedactFilter())
        logger.addHandler(handler)
    use_json = (fmt or settings.log_format).lower() == "json"
    handler.setFormatter(JsonFormatter() if use_json else logging.Formatter(TEXT_FORMAT))
    logger.setLevel((level or settings.log_level).upper())
    return logger
