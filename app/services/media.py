"""Your media library (logos, pictures, GIFs, short videos) and saved presets / brand kits."""
from __future__ import annotations

import json
import re
from pathlib import Path

from app.core.config import settings

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv"}
MEDIA_EXTS = IMAGE_EXTS | VIDEO_EXTS


def media_dir() -> Path:
    d = settings.storage_dir / "media"
    d.mkdir(parents=True, exist_ok=True)
    return d


def list_media() -> list[str]:
    return sorted(p.name for p in media_dir().iterdir() if p.suffix.lower() in MEDIA_EXTS)


def media_path(name: str | None) -> Path | None:
    if not name:
        return None
    p = media_dir() / Path(name).name
    return p if p.exists() and p.suffix.lower() in MEDIA_EXTS else None


def is_video(path: Path) -> bool:
    return path.suffix.lower() in VIDEO_EXTS


# ---- presets (saved settings, also used as brand kits) ----

def _presets_file() -> Path:
    return settings.storage_dir / "presets.json"


def load_presets() -> dict[str, dict]:
    f = _presets_file()
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def save_preset(name: str, options: dict) -> dict[str, dict]:
    name = re.sub(r"\s+", " ", name).strip()[:40]
    if not name:
        raise ValueError("Give the preset a name")
    data = load_presets()
    data[name] = options
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    _presets_file().write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def delete_preset(name: str) -> dict[str, dict]:
    data = load_presets()
    data.pop(name, None)
    _presets_file().write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data
