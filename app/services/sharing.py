"""Share links: a page per clip with the video, a download button and embed code."""
from __future__ import annotations

import json
import secrets
from html import escape
from pathlib import Path

from app.core.config import settings


def _file() -> Path:
    return settings.storage_dir / "shares.json"


def _load() -> dict:
    f = _file()
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def create(job_id: str, n: int) -> str:
    data = _load()
    for token, v in data.items():
        if v == {"job": job_id, "n": n}:
            return token
    token = secrets.token_urlsafe(9)
    data[token] = {"job": job_id, "n": n}
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    _file().write_text(json.dumps(data, indent=2), encoding="utf-8")
    return token


def resolve(token: str) -> tuple[str, int] | None:
    v = _load().get(token)
    return (v["job"], int(v["n"])) if v else None


def revoke(token: str) -> None:
    data = _load()
    data.pop(token, None)
    _file().write_text(json.dumps(data, indent=2), encoding="utf-8")


def page(title: str, token: str, base: str, aspect: str = "9 / 16") -> str:
    base, token = escape(base, quote=True), escape(token, quote=True)
    t, video = escape(title or "ReelCut clip"), f"{base}/share/{token}/video"
    embed = escape(f'<iframe src="{base}/share/{token}/embed" width="360" height="640" frameborder="0" allowfullscreen></iframe>')
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{t}</title><meta property="og:title" content="{t}"><meta property="og:video" content="{video}">
<style>body{{margin:0;font:15px/1.5 system-ui,sans-serif;background:#f3f3f5;color:#111;display:grid;place-items:center;min-height:100vh}}
main{{width:min(420px,92vw);padding:24px 0}}video{{width:100%;aspect-ratio:{aspect};background:#000;border-radius:18px}}
h1{{font-size:18px;margin:14px 0 10px}}a.b{{display:block;text-align:center;background:#111;color:#fff;border-radius:999px;padding:11px;text-decoration:none;font-weight:600}}
label{{display:block;font-size:12px;color:#666;margin:16px 0 6px}}textarea{{width:100%;box-sizing:border-box;height:72px;border-radius:10px;border:1px solid #ddd;padding:8px;font:12px monospace}}
small{{color:#888;display:block;margin-top:14px;text-align:center}}</style></head>
<body><main><video src="{video}" controls playsinline></video><h1>{t}</h1>
<a class="b" href="{video}?download=1" download>Download</a>
<label for="e">Embed on your site</label><textarea id="e" readonly onclick="this.select()">{embed}</textarea>
<small>Made with ReelCut</small></main></body></html>"""


def embed(token: str, base: str) -> str:
    base, token = escape(base, quote=True), escape(token, quote=True)
    return (f'<!doctype html><html><body style="margin:0;background:#000"><video src="{base}/share/{token}/video" '
            'controls playsinline style="width:100%;height:100vh;object-fit:contain"></video></body></html>')
