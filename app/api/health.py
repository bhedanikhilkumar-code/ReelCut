"""Health check endpoint: is the server up, and is everything it needs available?"""
import os
import shutil
import tempfile

from fastapi import APIRouter

from app.core.config import settings

router = APIRouter(tags=["health"])


def _storage_writable() -> bool:
    try:
        settings.storage_dir.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(dir=settings.storage_dir, prefix=".health-")
        os.close(fd)
        os.unlink(name)
        return True
    except OSError:
        return False


@router.get("/health")
def health() -> dict:
    """``status`` is "ok" whenever the server answers; the other fields say what will and will not work.

    Never includes keys, tokens or paths.
    """
    ffmpeg = shutil.which("ffmpeg") is not None
    ffprobe = shutil.which("ffprobe") is not None
    storage = _storage_writable()
    problems = [msg for ok, msg in (
        (ffmpeg, "FFmpeg is not installed or not on PATH"),
        (ffprobe, "ffprobe (part of FFmpeg) is not installed or not on PATH"),
        (storage, "The storage folder is not writable"),
    ) if not ok]
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": settings.version,
        "ffmpeg": ffmpeg,
        "ffprobe": ffprobe,
        "storage_writable": storage,
        "whisper_model": settings.whisper_model,
        "llm": bool(settings.llm_base_url),
        "ready": not problems,
        "problems": problems,
    }
