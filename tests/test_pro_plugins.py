"""Sharper upscale and the optional Piper voiceover plugin."""
import pytest

from app.core.config import settings
from app.core.models import JobOptions
from app.services import pro, voice
from app.services.renderer import Fx, build_filter


def test_enhance_filter():
    g = build_filter(None, "9:16", "card", fx=Fx(enhance=True))
    assert "flags=lanczos" in g and "unsharp" in g
    assert "unsharp" not in build_filter(None, "9:16", "card")
    assert pro.plan_clip(JobOptions(enhance=True), [], 0, 5).fx.enhance


def test_voiceover_needs_piper(monkeypatch):
    monkeypatch.setattr(settings, "piper_model", None)
    assert not voice.available()
    with pytest.raises(voice.VoiceError):
        voice.speak("hello")
