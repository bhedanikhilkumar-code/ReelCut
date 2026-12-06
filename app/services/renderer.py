"""Render a clip with FFmpeg in 9:16, 4:5 or 1:1, with captions burned in.

Layouts:
- ``card``: blurred full-frame background with the original centred (nothing cropped)
- ``crop``: fill the frame, cropping around ``crop_x`` (0..1 centre of interest, e.g. a face)
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Literal

AspectRatio = Literal["9:16", "4:5", "1:1"]
Layout = Literal["card", "crop"]

SIZES: dict[str, tuple[int, int]] = {"9:16": (1080, 1920), "4:5": (1080, 1350), "1:1": (1080, 1080)}


class RenderError(RuntimeError):
    pass


def output_size(aspect: AspectRatio) -> tuple[int, int]:
    if aspect not in SIZES:
        raise ValueError(f"Unsupported aspect ratio {aspect}")
    return SIZES[aspect]


def _escape_filter_path(path: Path) -> str:
    return str(path).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def build_filter(
    subtitles: Path | None,
    aspect: AspectRatio = "9:16",
    layout: Layout = "card",
    crop_x: float = 0.5,
) -> str:
    w, h = output_size(aspect)
    if layout == "card":
        graph = (
            f"[0:v]split=2[bg][fg];"
            f"[bg]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},boxblur=20:2[bgb];"
            f"[fg]scale={w}:{h}:force_original_aspect_ratio=decrease[fgs];"
            f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2,setsar=1"
        )
    elif layout == "crop":
        cx = min(max(crop_x, 0.0), 1.0)
        graph = (
            f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,"
            f"crop={w}:{h}:x='max(0,min(iw-{w},iw*{cx:.4f}-{w}/2))':y='(ih-{h})/2',setsar=1"
        )
    else:
        raise ValueError(f"Unknown layout {layout}")
    if subtitles is not None:
        graph += f",subtitles='{_escape_filter_path(subtitles)}'"
    return graph + "[v]"


def build_command(
    source: Path, out: Path, start: float, end: float, subtitles: Path | None,
    aspect: AspectRatio = "9:16", layout: Layout = "card", crop_x: float = 0.5,
) -> list[str]:
    return [
        "ffmpeg", "-y", "-loglevel", "error",
        "-ss", f"{start:.3f}", "-to", f"{end:.3f}", "-i", str(source),
        "-filter_complex", build_filter(subtitles, aspect, layout, crop_x),
        "-map", "[v]", "-map", "0:a?",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        str(out),
    ]


def render_clip(
    source: Path, out: Path, start: float, end: float, subtitles: Path | None = None,
    aspect: AspectRatio = "9:16", layout: Layout = "card", crop_x: float = 0.5,
) -> Path:
    if shutil.which("ffmpeg") is None:
        raise RenderError("ffmpeg is not installed or not on PATH")
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = build_command(source, out, start, end, subtitles, aspect, layout, crop_x)
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not out.exists():
        raise RenderError(proc.stderr.strip() or "ffmpeg failed")
    return out
