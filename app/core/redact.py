"""Scrub secrets (tokens, API keys, passwords) from text before it is logged or shown."""
from __future__ import annotations

import logging
import re

from app.core.config import settings

# key=value in URLs / form bodies, JSON "key": "value", and Authorization headers.
_PARAM = re.compile(
    r"(?i)\b(access_token|refresh_token|client_secret|app_secret|fb_exchange_token|api_key|apikey|key|token|"
    r"password|secret|sig|signature)=([^&\s\"'<>]+)"
)
_JSON = re.compile(r"(?i)(\"(?:access_token|refresh_token|client_secret|api_key|password|token|secret)\"\s*:\s*\")([^\"]+)")
_AUTH = re.compile(r"(?i)\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{6,}")
MASK = "***"


def _known_secrets() -> list[str]:
    vals = [settings.api_key, settings.llm_api_key, settings.pexels_key, settings.image_api_key]
    for pair in (settings.users or "").split(","):
        if ":" in pair:
            vals.append(pair.split(":", 1)[1])
    return [v for v in vals if v and len(v) >= 4]


def redact(text: object) -> str:
    """Return ``text`` as a string with secrets replaced by ``***``."""
    s = str(text)
    s = _PARAM.sub(lambda m: f"{m.group(1)}={MASK}", s)
    s = _JSON.sub(lambda m: f"{m.group(1)}{MASK}", s)
    s = _AUTH.sub(lambda m: f"{m.group(1)} {MASK}", s)
    for secret in _known_secrets():
        s = s.replace(secret, MASK)
    return s


class RedactFilter(logging.Filter):
    """Logging filter that redacts the final message and any exception text."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
        except Exception:  # noqa: BLE001 - never break logging
            return True
        clean = redact(msg)
        if clean != msg:
            record.msg, record.args = clean, None
        if record.exc_info and record.exc_info[1] is not None:
            exc = record.exc_info[1]
            text = str(exc)
            if redact(text) != text:
                record.exc_text = redact(logging.Formatter().formatException(record.exc_info))
        return True
