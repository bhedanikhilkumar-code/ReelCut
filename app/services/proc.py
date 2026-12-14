"""Run FFmpeg / ffprobe / Piper safely: argument lists only, a timeout, and readable errors."""
from __future__ import annotations

import subprocess
from collections.abc import Sequence
from typing import Any

from app.core.config import settings

INSTALL_HINT = {
    "ffmpeg": "FFmpeg is not installed or not on PATH. Install it (see the README) and restart ReelCut.",
    "ffprobe": "ffprobe (part of FFmpeg) is not installed or not on PATH. Install FFmpeg and restart ReelCut.",
    "piper": "Piper is not installed or not on PATH: pip install piper-tts",
}


class ToolMissing(FileNotFoundError):
    """The program (ffmpeg, ffprobe, piper) could not be started."""

    def __init__(self, tool: str):
        super().__init__(INSTALL_HINT.get(tool, f"{tool} is not installed or not on PATH"))
        self.tool = tool


class ToolTimeout(RuntimeError):
    """The program ran longer than its timeout and was stopped."""


class ToolFailed(subprocess.CalledProcessError):
    """Non-zero exit with ``check=True``; ``str()`` shows the program's own last error line."""

    def __str__(self) -> str:
        err = self.stderr.decode(errors="replace") if isinstance(self.stderr, bytes) else (self.stderr or "")
        last = [ln for ln in err.strip().splitlines() if ln.strip()][-1:] or [f"exit status {self.returncode}"]
        return f"{self.cmd[0]} failed: {last[0][:300]}"


def run(cmd: Sequence[str], *, timeout: float | None = None, check: bool = False,
        **kwargs: Any) -> subprocess.CompletedProcess:
    """``subprocess.run`` with no shell, a default timeout (REELCUT_FFMPEG_TIMEOUT) and friendly errors."""
    if isinstance(cmd, str) or kwargs.get("shell"):
        raise ValueError("proc.run takes an argument list and never uses a shell")
    cmd = [str(c) for c in cmd]
    if check and "stderr" not in kwargs and not kwargs.get("capture_output"):
        kwargs["stderr"] = subprocess.PIPE
    limit = timeout if timeout is not None else settings.ffmpeg_timeout
    try:
        proc = subprocess.run(cmd, timeout=limit or None, **kwargs)
    except FileNotFoundError as exc:
        raise ToolMissing(cmd[0]) from exc
    except subprocess.TimeoutExpired as exc:
        raise ToolTimeout(f"{cmd[0]} took longer than {limit:.0f} seconds and was stopped") from exc
    if check and proc.returncode != 0:
        raise ToolFailed(proc.returncode, cmd, proc.stdout, proc.stderr)
    return proc
