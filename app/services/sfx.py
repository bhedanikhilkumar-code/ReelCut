"""A tiny sound-effects pack generated with FFmpeg on first use (no downloads, no licences)."""
from __future__ import annotations

from pathlib import Path

from app.core.config import settings
from app.services import proc

# name -> lavfi source graph
SOUNDS = {
    "whoosh": "anoisesrc=color=pink:duration=0.45:amplitude=0.6,bandpass=f=1800:width_type=o:w=2,"
              "afade=t=in:d=0.2,afade=t=out:st=0.2:d=0.25",
    "pop": "sine=f=520:duration=0.12,afade=t=out:st=0.02:d=0.1,volume=1.4",
    "ding": "sine=f=1320:duration=0.6,afade=t=out:st=0.05:d=0.55",
    "bass": "sine=f=60:duration=0.5,afade=t=out:st=0.05:d=0.45,volume=2",
}


def sfx_dir() -> Path:
    d = settings.storage_dir / "sfx"
    d.mkdir(parents=True, exist_ok=True)
    return d


def sound(name: str) -> Path:
    """Path to a generated effect, creating it the first time."""
    if name not in SOUNDS:
        raise ValueError(f"Unknown sound effect {name}")
    path = sfx_dir() / f"{name}.wav"
    if not path.exists():
        proc.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", SOUNDS[name],
                        "-ac", "2", "-ar", "48000", str(path)], check=True)
    return path


def place(cut_points: list[float], zoom_starts: list[float], limit: int = 12) -> list[tuple[str, float]]:
    """Whoosh on jump cuts, pop on punch-ins; at most ``limit`` and never closer than 1.2 s."""
    events = sorted([(t, "whoosh") for t in cut_points] + [(t, "pop") for t in zoom_starts])
    out: list[tuple[str, float]] = []
    for t, name in events:
        if out and t - out[-1][1] < 1.2:
            continue
        out.append((name, max(t - (0.2 if name == "whoosh" else 0), 0)))
    return out[:limit]
