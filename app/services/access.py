"""Optional access control for using ReelCut from other devices or apps.

- On this computer (127.0.0.1 / ::1) nothing is asked, exactly as before.
- REELCUT_API_KEY: other apps send ``X-API-Key: <key>`` or ``Authorization: Bearer <key>``.
- REELCUT_USERS="asha:pass1,ravi:pass2": teammates on your Wi-Fi sign in with a browser password box.
- Share pages (/share/...) and /health stay open so shared links work.
When neither is set, the server behaves as before.
"""
from __future__ import annotations

import base64
import hmac

from app.core.config import settings

OPEN_PREFIXES = ("/share/", "/health")
LOCAL = {"127.0.0.1", "::1", "localhost", "testclient"}


def users() -> dict[str, str]:
    out = {}
    for pair in (settings.users or "").split(","):
        if ":" in pair:
            u, p = pair.split(":", 1)
            if u.strip():
                out[u.strip()] = p
    return out


def allowed(path: str, client_host: str | None, headers) -> bool:
    if not settings.api_key and not settings.users:
        return True
    if client_host in LOCAL or any(path.startswith(p) for p in OPEN_PREFIXES):
        return True
    key = headers.get("x-api-key") or ""
    auth = headers.get("authorization") or ""
    if settings.api_key:
        if key and hmac.compare_digest(key, settings.api_key):
            return True
        if auth.lower().startswith("bearer ") and hmac.compare_digest(auth[7:].strip(), settings.api_key):
            return True
    if settings.users and auth.lower().startswith("basic "):
        try:
            user, _, pw = base64.b64decode(auth[6:]).decode().partition(":")
        except (ValueError, UnicodeDecodeError):
            return False
        known = users().get(user)
        return known is not None and hmac.compare_digest(known, pw)
    return False
