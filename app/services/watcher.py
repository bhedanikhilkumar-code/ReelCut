"""Auto-import: watch a YouTube channel or playlist and clip every new upload with your saved settings."""
from __future__ import annotations

import json
import logging
import secrets
import time
from pathlib import Path

from app.core.config import settings

log = logging.getLogger(__name__)


def _file() -> Path:
    return settings.storage_dir / "watch.json"


def load() -> list[dict]:
    f = _file()
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else []


def _save(items: list[dict]) -> None:
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    _file().write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")


def feed_url(url: str) -> str:
    """Channel pages are read from their Videos tab; playlists as they are."""
    u = url.strip().rstrip("/")
    if "list=" in u or u.endswith("/videos") or u.endswith("/streams"):
        return u
    return u + "/videos"


def latest(url: str, limit: int = 5) -> list[dict]:
    import yt_dlp

    from app.services.downloader import entries_to_videos

    opts = {"extract_flat": "in_playlist", "playlistend": limit, "quiet": True, "no_warnings": True,
            "socket_timeout": settings.download_socket_timeout}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(feed_url(url), download=False)
    return entries_to_videos(info.get("entries") or [], limit)


def add(url: str, options: dict, every_minutes: int = 60) -> dict:
    """Start watching; videos already on the channel are marked seen, so only new uploads are clipped."""
    try:
        seen = [v["url"] for v in latest(url, 15)]
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"Could not read that channel: {exc}") from exc
    item = {"id": secrets.token_hex(5), "url": url, "options": options, "every": max(15, every_minutes),
            "seen": seen, "last": time.time(), "jobs": []}
    items = load()
    items.append(item)
    _save(items)
    return item


def remove(item_id: str) -> None:
    _save([i for i in load() if i["id"] != item_id])


def run_due(start_job=None, now: float | None = None) -> int:
    """Check watches whose interval passed; start a job per new video. Returns jobs started."""
    from app.core import store
    from app.core.models import JobOptions

    now = now or time.time()
    started = 0
    items = load()
    for item in items:
        if now - item.get("last", 0) < item["every"] * 60:
            continue
        item["last"] = now
        try:
            videos = latest(item["url"], 5)
        except Exception as exc:  # noqa: BLE001
            log.warning("Watch %s failed: %s", item["url"], exc)
            continue
        for v in reversed(videos):
            if v["url"] in item["seen"]:
                continue
            item["seen"].append(v["url"])
            job = store.create(v["url"], JobOptions(**item["options"]))
            store.update(job, title=v.get("title", ""))
            item["jobs"].append(job.id)
            if start_job:
                start_job(job)
            started += 1
        item["seen"] = item["seen"][-200:]
    _save(items)
    return started
