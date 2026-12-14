"""Local post scheduler: clips are posted at the chosen time while ReelCut is running."""
from __future__ import annotations

import json
import logging
import secrets
import threading
from datetime import datetime, timezone
from pathlib import Path

from app.core import store
from app.core.config import settings
from app.core.redact import redact

log = logging.getLogger(__name__)
_lock = threading.Lock()


def _file() -> Path:
    return settings.storage_dir / "schedule.json"


def load() -> list[dict]:
    f = _file()
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else []


def _save(items: list[dict]) -> None:
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    _file().write_text(json.dumps(items, indent=2), encoding="utf-8")


def parse_when(when: str) -> datetime:
    dt = datetime.fromisoformat(when.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("Give the time with its timezone, e.g. 2026-12-12T18:30:00+05:30")
    return dt


def add(job_id: str, n: int, platform: str, when: str, account: str | None = None) -> dict:
    from app.services.posting import PLATFORMS

    if platform not in PLATFORMS:
        raise ValueError(f"Unknown platform {platform}")
    dt = parse_when(when)
    item = {"id": secrets.token_hex(5), "job_id": job_id, "n": n, "platform": platform, "account": account,
            "when": dt.isoformat(), "status": "scheduled", "url": None, "error": None}
    with _lock:
        items = load()
        items.append(item)
        _save(items)
    return item


def cancel(item_id: str) -> bool:
    with _lock:
        items = load()
        keep = [i for i in items if not (i["id"] == item_id and i["status"] == "scheduled")]
        _save(keep)
    return len(keep) != len(items)


def run_due(now: datetime | None = None) -> list[dict]:
    """Post everything that is due. Returns the items handled this time."""
    from app.services import posting

    now = now or datetime.now(timezone.utc)
    done = []
    with _lock:
        items = load()
        for item in items:
            if item["status"] != "scheduled" or parse_when(item["when"]) > now:
                continue
            job = store.get(item["job_id"])
            try:
                if job is None:
                    raise posting.PostError("The project was deleted")
                item["url"] = posting.post(job, item["n"], item["platform"], item.get("account"))
                item["status"] = "posted"
            except Exception as exc:  # noqa: BLE001 - keep the scheduler alive
                item["status"], item["error"] = "failed", redact(exc)
                log.warning("Scheduled post %s failed: %s", item["id"], exc)
            done.append(item)
        _save(items)
    return done
