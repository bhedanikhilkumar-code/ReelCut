import subprocess
import sys

import pytest

from app.core.config import settings
from app.services import proc


def test_runs_argument_lists_and_returns_output():
    res = proc.run([sys.executable, "-c", "print('hi')"], capture_output=True, text=True)
    assert res.returncode == 0 and res.stdout.strip() == "hi"


def test_refuses_shell_strings():
    with pytest.raises(ValueError):
        proc.run("echo hi")
    with pytest.raises(ValueError):
        proc.run(["echo", "hi"], shell=True)


def test_missing_tool_gives_install_hint():
    with pytest.raises(proc.ToolMissing) as err:
        proc.run(["ffmpeg-definitely-not-installed-xyz"])
    assert isinstance(err.value, FileNotFoundError)
    with pytest.raises(proc.ToolMissing, match="FFmpeg is not installed"):
        raise proc.ToolMissing("ffmpeg")


def test_timeout_stops_the_program(monkeypatch):
    with pytest.raises(proc.ToolTimeout, match="took longer than"):
        proc.run([sys.executable, "-c", "import time; time.sleep(5)"], timeout=0.5)
    monkeypatch.setattr(settings, "ffmpeg_timeout", 0.5)  # the default comes from settings
    with pytest.raises(proc.ToolTimeout):
        proc.run([sys.executable, "-c", "import time; time.sleep(5)"])


def test_check_failure_shows_last_error_line():
    with pytest.raises(subprocess.CalledProcessError) as err:
        proc.run([sys.executable, "-c", "import sys; sys.stderr.write('noise\\nInvalid data found\\n'); sys.exit(1)"],
                 check=True)
    assert isinstance(err.value, proc.ToolFailed)
    assert str(err.value).endswith("failed: Invalid data found")


def test_renderer_reports_missing_ffmpeg_as_render_error(monkeypatch, tmp_path):
    from app.services import renderer

    monkeypatch.setattr(renderer.shutil, "which", lambda name: "/usr/bin/ffmpeg")

    def missing(*a, **k):
        raise proc.ToolMissing("ffmpeg")

    monkeypatch.setattr(renderer.proc, "run", missing)
    with pytest.raises(renderer.RenderError, match="FFmpeg is not installed"):
        renderer.render_clip(tmp_path / "in.mp4", tmp_path / "out.mp4", 0, 5, None)


def test_voice_reports_missing_piper(monkeypatch, tmp_path):
    from app.services import voice

    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    monkeypatch.setattr(voice, "available", lambda: True)

    def missing(*a, **k):
        raise proc.ToolMissing("piper")

    monkeypatch.setattr(voice.proc, "run", missing)
    with pytest.raises(voice.VoiceError, match="Piper"):
        voice.speak("hello")
