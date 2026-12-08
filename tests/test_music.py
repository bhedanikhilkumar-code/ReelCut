import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.services.renderer import build_audio_filter, build_command, has_audio, render_clip

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


def test_audio_filter_ducks_under_voice():
    f = build_audio_filter(0.2)
    assert "sidechaincompress" in f and "volume=0.200" in f and f.endswith("[a]")
    assert build_audio_filter(0.3, has_voice=False) == "[1:a]volume=0.300[a]"


def test_command_with_music(tmp_path):
    cmd = build_command(tmp_path / "in.mp4", tmp_path / "o.mp4", 0, 5, None, music=tmp_path / "m.mp3")
    assert "-stream_loop" in cmd and "[a]" in cmd and "5.000" in cmd


@needs_ffmpeg
def test_render_with_music(tmp_path):
    src, music = tmp_path / "src.mp4", tmp_path / "bed.mp3"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=10:duration=4",
                    "-f", "lavfi", "-i", "sine=frequency=300:duration=4", "-shortest", str(src)], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=800:duration=1", str(music)], check=True)
    out = render_clip(src, tmp_path / "out.mp4", 0, 3, None, aspect="1:1", music=music)
    assert has_audio(out)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                               capture_output=True, text=True).stdout)
    assert 2.5 < dur < 3.6


def test_music_upload_and_list(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    from app.main import create_app

    client = TestClient(create_app())
    assert client.post("/music", files={"file": ("x.txt", b"no")}).status_code == 422
    assert client.post("/music", files={"file": ("lofi.mp3", b"ID3")}).status_code == 201
    assert client.get("/music").json() == ["lofi.mp3"]
