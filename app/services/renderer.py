"""Render a vertical 9:16 clip with FFmpeg: blurred background + captions."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

WIDTH, HEIGHT = 1080, 1920


class RenderError(RuntimeError):
    pass


def _escape_filter_path(path: Path) -> str:
    # FFmpeg filter args need ':' and '\'' escaped
    return str(path).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def build_filter(subtitles: Path | None) -> str:
    fg_h = int(WIDTH * 9 / 16)  # 16:9 source fits full width
    graph = (
        f"[0:v]split=2[bg][fg];"
        f"[bg]scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,"
        f"crop={WIDTH}:{HEIGHT},boxblur=20:2[bgb];"
        f"[fg]scale={WIDTH}:{fg_h}:force_original_aspect_ratio=decrease[fgs];"
        f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2,setsar=1"
    )
    if subtitles is not None:
        graph += f",subtitles='{_escape_filter_path(subtitles)}'"
    return graph + "[v]"


def build_command(source: Path, out: Path, start: float, end: float, subtitles: Path | None) -> list[str]:
    return [
        "ffmpeg", "-y", "-loglevel", "error",
        "-ss", f"{start:.3f}", "-to", f"{end:.3f}", "-i", str(source),
        "-filter_complex", build_filter(subtitles),
        "-map", "[v]", "-map", "0:a?",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        str(out),
    ]


def render_clip(source: Path, out: Path, start: float, end: float, subtitles: Path | None = None) -> Path:
    if shutil.which("ffmpeg") is None:
        raise RenderError("ffmpeg is not installed or not on PATH")
    out.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(build_command(source, out, start, end, subtitles), capture_output=True, text=True)
    if proc.returncode != 0 or not out.exists():
        raise RenderError(proc.stderr.strip() or "ffmpeg failed")
    return out
