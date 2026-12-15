"""Desktop launcher used by the Windows installer (and `python -m app.desktop`).

Starts the ReelCut server on a free local port, opens the browser and keeps
user data in a per-user folder instead of the install directory.
"""
from __future__ import annotations

import argparse
import os
import shutil
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path


def bundle_dir() -> Path:
    """Folder holding bundled files (PyInstaller sets ``sys._MEIPASS``)."""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))


def data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "ReelCut"


def prepare_env() -> Path:
    """Put bundled FFmpeg on PATH and point storage at the user's data folder."""
    ffmpeg_dir = bundle_dir() / "ffmpeg"
    if ffmpeg_dir.is_dir():
        os.environ["PATH"] = str(ffmpeg_dir) + os.pathsep + os.environ.get("PATH", "")
    data = data_dir()
    os.environ.setdefault("REELCUT_STORAGE_DIR", str(data / "storage"))
    os.environ.setdefault("HF_HOME", str(data / "models"))  # Whisper model cache
    Path(os.environ["REELCUT_STORAGE_DIR"]).mkdir(parents=True, exist_ok=True)
    return data


def free_port(preferred: int = 8000) -> int:
    for port in (preferred, 0):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                return s.getsockname()[1]
            except OSError:
                continue
    raise RuntimeError("No free port")


def self_check() -> int:
    """Used by CI to prove the packaged app starts: imports and tools are present."""
    prepare_env()
    import cv2  # noqa: F401
    import faster_whisper  # noqa: F401
    import yt_dlp  # noqa: F401

    from app.main import STATIC_DIR, create_app

    create_app()
    problems = []
    if shutil.which("ffmpeg") is None:
        problems.append("ffmpeg not found")
    if not (STATIC_DIR / "index.html").exists():
        problems.append("web UI missing")
    from app.services.face_tracker import haar_file

    if not Path(haar_file()).exists():
        problems.append("face model missing")
    print("OK" if not problems else "FAILED: " + ", ".join(problems))
    return 1 if problems else 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="ReelCut")
    p.add_argument("--check", action="store_true", help="verify the install and exit")
    p.add_argument("--no-browser", action="store_true")
    p.add_argument("--port", type=int, default=8000)
    args = p.parse_args(argv)
    if args.check:
        return self_check()

    data = prepare_env()
    import uvicorn

    from app.main import create_app

    port = free_port(args.port)
    url = f"http://127.0.0.1:{port}"
    print(f"ReelCut is running at {url}\nYour clips are saved in {data}\nClose this window to stop ReelCut.")
    if not args.no_browser:
        def open_browser() -> None:
            time.sleep(2)
            webbrowser.open(url)

        threading.Thread(target=open_browser, daemon=True).start()
    uvicorn.run(create_app(), host="127.0.0.1", port=port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
