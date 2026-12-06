"""Download source videos from YouTube (or any yt-dlp supported site)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yt_dlp

YOUTUBE_RE = re.compile(
    r"^(https?://)?(www\.|m\.)?(youtube\.com/(watch\?v=|shorts/|live/)|youtu\.be/)[\w-]{6,}"
)


class DownloadError(RuntimeError):
    """Raised when a video cannot be downloaded."""


@dataclass
class DownloadResult:
    path: Path
    title: str
    duration: float
    video_id: str


def is_youtube_url(url: str) -> bool:
    return bool(YOUTUBE_RE.match(url.strip()))


def download_video(url: str, out_dir: Path, max_height: int = 1080) -> DownloadResult:
    """Download the best mp4 up to ``max_height`` into ``out_dir/source.mp4``."""
    if not is_youtube_url(url):
        raise DownloadError(f"Not a valid YouTube URL: {url}")

    out_dir.mkdir(parents=True, exist_ok=True)
    opts = {
        "format": f"bv*[height<={max_height}][ext=mp4]+ba[ext=m4a]/b[height<={max_height}]/b",
        "merge_output_format": "mp4",
        "outtmpl": str(out_dir / "source.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
    except yt_dlp.utils.DownloadError as exc:  # pragma: no cover - network
        raise DownloadError(str(exc)) from exc

    path = out_dir / "source.mp4"
    if not path.exists():
        raise DownloadError("Download finished but source.mp4 was not created")

    return DownloadResult(
        path=path,
        title=info.get("title", ""),
        duration=float(info.get("duration") or 0),
        video_id=info.get("id", ""),
    )
