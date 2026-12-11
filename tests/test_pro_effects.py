"""Auto-zoom, clean audio, fades, progress bar and sound effects."""
import shutil

import pytest

from app.core.models import JobOptions
from app.services import pro, sfx
from app.services.renderer import build_command
from app.services.transcriber import Word

WORDS = [Word(0.2, 0.5, "This"), Word(0.6, 0.9, "is"), Word(1.0, 1.4, "the"), Word(1.5, 2.0, "secret!"),
         Word(6.0, 6.4, "3"), Word(6.5, 6.9, "steps")]


def test_zoom_ranges_on_strong_words():
    z = pro.zoom_ranges(WORDS, 10)
    assert z[0] == (1.5, 3.1) and z[1][0] == 6.0


def test_zoom_fallback_every_five_seconds():
    assert pro.zoom_ranges([Word(0, 1, "plain")], 12)[:2] == [(1.0, 2.6), (6.0, 7.6)]


def test_effects_reach_fx_and_command(tmp_path, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg not installed")
    opts = JobOptions(auto_zoom=True, clean_audio=True, transition="fade", progress_bar=True, sfx=True, remove_silence=True)
    plan = pro.plan_clip(opts, WORDS, 0, 10)
    fx = plan.fx
    assert fx.zoom and fx.clean_audio and fx.fade == 0.25 and fx.progress_bar == "FFD400" and fx.sfx
    cmd = " ".join(build_command(tmp_path / "i.mp4", tmp_path / "o.mp4", 0, 10, None, fx=fx))
    for bit in ("eval=frame", "afftdn", "loudnorm", "fade=t=in", "color=c=0xFFD400", "adelay"):
        assert bit in cmd


def test_off_means_no_effects():
    fx = pro.plan_clip(JobOptions(), WORDS, 0, 10).fx
    assert not (fx.zoom or fx.clean_audio or fx.fade or fx.progress_bar or fx.sfx)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_sfx_pack_is_generated(tmp_path, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    for name in sfx.SOUNDS:
        assert sfx.sound(name).stat().st_size > 1000
    assert sfx.place([1.0, 1.5, 5.0], [3.0]) == [("whoosh", 0.8), ("pop", 3.0), ("whoosh", 4.8)]
