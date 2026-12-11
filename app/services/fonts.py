"""User-uploaded caption fonts (TTF / OTF) stored in <storage>/fonts and passed to libass."""
from __future__ import annotations

import struct
from pathlib import Path

from app.core.config import settings

FONT_EXTS = {".ttf", ".otf"}


def fonts_dir() -> Path:
    d = settings.storage_dir / "fonts"
    d.mkdir(parents=True, exist_ok=True)
    return d


def list_fonts() -> list[str]:
    return sorted(p.name for p in fonts_dir().iterdir() if p.suffix.lower() in FONT_EXTS)


def font_path(name: str | None) -> Path | None:
    if not name:
        return None
    p = fonts_dir() / Path(name).name
    return p if p.exists() and p.suffix.lower() in FONT_EXTS else None


def family_name(path: Path) -> str | None:
    """Read the font family (name ID 1, or 16 when present) from a TTF/OTF 'name' table."""
    data = path.read_bytes()
    try:
        num = struct.unpack(">H", data[4:6])[0]
        for i in range(num):
            tag, _, off, _ = struct.unpack(">4sIII", data[12 + 16 * i: 28 + 16 * i])
            if tag != b"name":
                continue
            _, count, str_off = struct.unpack(">HHH", data[off: off + 6])
            found: dict[int, str] = {}
            for j in range(count):
                pid, eid, lang, nid, length, soff = struct.unpack(">6H", data[off + 6 + 12 * j: off + 18 + 12 * j])
                if nid not in (1, 16) or nid in found:
                    continue
                raw = data[off + str_off + soff: off + str_off + soff + length]
                found[nid] = raw.decode("utf-16-be" if pid in (0, 3) else "latin-1", errors="ignore").strip("\x00")
            return found.get(16) or found.get(1)
    except struct.error:
        return None
    return None
