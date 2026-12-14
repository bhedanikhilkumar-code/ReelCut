"""Download source videos from YouTube (or any yt-dlp supported site)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yt_dlp

from app.core.config import settings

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


SUPPORTED_SITES = ("YouTube", "Vimeo", "Twitch", "Kick", "Loom", "Rumble", "Dailymotion", "Wistia", "Vidyard",
                   "Streamable", "Facebook", "Instagram", "X", "TikTok", "Google Drive (public)", "Dropbox (public)",
                   "direct .mp4 links")
URL_RE = re.compile(r"^https?://[^\s/$.?#][^\s]*$", re.I)


def is_supported_url(url: str) -> bool:
    """Any public http(s) link; yt-dlp knows 1,800+ sites and falls back to direct media links."""
    url = (url or "").strip()
    return len(url) <= 2048 and bool(URL_RE.match(url))


def download_video(url: str, out_dir: Path, max_height: int = 1080) -> DownloadResult:
    """Download the best mp4 up to ``max_height`` into ``out_dir/source.mp4``."""
    if not is_supported_url(url):
        raise DownloadError(f"Not a web link: {url}")

    out_dir.mkdir(parents=True, exist_ok=True)
    opts = {
        "format": f"bv*[height<={max_height}][ext=mp4]+ba[ext=m4a]/b[height<={max_height}]/b",
        "merge_output_format": "mp4",
        "outtmpl": str(out_dir / "source.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "socket_timeout": settings.download_socket_timeout,  # never hang on a dead connection
        "retries": 3,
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


PLAYLIST_RE = re.compile(r"^(https?://)?(www\.|m\.)?youtube\.com/(playlist\?|watch\?.*&)list=([\w-]{10,})")


def is_playlist_url(url: str) -> bool:
    return bool(PLAYLIST_RE.match(url.strip()))


def playlist_id(url: str) -> str | None:
    m = PLAYLIST_RE.match(url.strip())
    return m.group(4) if m else None


def list_playlist(url: str, limit: int = 10) -> list[dict]:
    """Return ``[{"url", "title"}]`` for up to ``limit`` videos in a playlist (no download)."""
    pid = playlist_id(url)
    if pid is None:
        raise DownloadError(f"Not a YouTube playlist URL: {url}")
    opts = {"extract_flat": "in_playlist", "playlistend": limit, "quiet": True, "no_warnings": True,
            "socket_timeout": settings.download_socket_timeout}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(f"https://www.youtube.com/playlist?list={pid}", download=False)
    except yt_dlp.utils.DownloadError as exc:  # pragma: no cover - network
        raise DownloadError(str(exc)) from exc
    return entries_to_videos(info.get("entries") or [], limit)


def entries_to_videos(entries: list[dict], limit: int) -> list[dict]:
    videos = []
    for e in entries:
        vid = e.get("id")
        if not vid or e.get("title") in ("[Private video]", "[Deleted video]"):
            continue
        videos.append({"url": f"https://www.youtube.com/watch?v={vid}", "title": e.get("title", "")})
        if len(videos) >= limit:
            break
    return videos
