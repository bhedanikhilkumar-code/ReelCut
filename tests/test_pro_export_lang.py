"""Thumbnails, per-platform posts, 99 languages, other import sites and caption translation."""
import shutil
import subprocess

import pytest

from app.core.models import JobOptions
from app.services import llm, metadata, pro, thumbnail, translate
from app.services.transcriber import SUPPORTED_LANGUAGES, Word

WORDS = [Word(0, .4, "hello"), Word(.5, .9, "friends."), Word(2, 2.4, "good"), Word(2.5, 2.9, "morning")]


def test_languages():
    assert len(SUPPORTED_LANGUAGES) == 101  # 100 Whisper codes incl. Cantonese, plus auto and {"mr", "ta", "bn", "gu"} <= SUPPORTED_LANGUAGES
    assert JobOptions(language="ta").language == "ta"
    with pytest.raises(ValueError):
        JobOptions(language="xx")
    with pytest.raises(ValueError):
        JobOptions(translate_to="auto")


def test_template_posts_fit_limits(monkeypatch):
    monkeypatch.setattr(llm, "is_enabled", lambda: False)
    posts = metadata.platform_posts("A" * 100, "desc " * 80, ["#shorts", "#money", "#tips", "#india"], "text")
    assert set(posts) == set(metadata.PLATFORMS)
    assert len(posts["x"]) <= 280 and len(posts["tiktok"]) <= 150 and "#shorts" in posts["youtube"]


def test_translation_spreads_over_time(monkeypatch):
    monkeypatch.setattr(llm, "is_enabled", lambda: True)
    monkeypatch.setattr(llm, "chat_json", lambda s, u: {"lines": ["namaste dosto", "suprabhat"]})
    out = translate.translate_words(WORDS, "hi")
    assert [w.text for w in out] == ["namaste", "dosto", "suprabhat"]
    assert out[0].start == 0 and out[1].end == .9 and out[2].start == 2


def test_translation_without_engine_keeps_captions(monkeypatch, tmp_path):
    monkeypatch.setattr(llm, "is_enabled", lambda: False)
    monkeypatch.setattr(translate, "available", lambda: None)
    opts = JobOptions(translate_to="es")
    plan = pro.plan_clip(opts, WORDS, 0, 3)
    pro.caption_extras(opts, plan, tmp_path, 0)
    assert plan.words == WORDS and "not translated" in plan.warnings[0]


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_thumbnail(tmp_path):
    src = tmp_path / "s.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=25:duration=4", str(src)], check=True)
    at = thumbnail.best_time(src, 0, 4)
    assert 0 <= at <= 4
    out = thumbnail.make_thumbnail(src, tmp_path / "t.jpg", at, (540, 960), "सबसे बड़ी गलती", "9:16", "card", 0.5, "#ff5a1f")
    w, h = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(out)],
                          capture_output=True, text=True).stdout.strip().split(",")
    assert (int(w), int(h)) == (540, 960) and not (tmp_path / "t.ass").exists()


def test_translation_failure_keeps_original_captions(monkeypatch, tmp_path):
    from app.core.models import JobOptions
    from app.services import pro, translate
    from app.services.transcriber import Word

    def fail(words, target, source=None):
        raise translate.TranslateError("no engine")

    monkeypatch.setattr(translate, "translate_words", fail)
    words = [Word(0.0, 0.5, "namaste"), Word(0.5, 1.0, "dosto")]
    opts = JobOptions(translate_to="en")
    plan = pro.plan_clip(opts, words, 0.0, 1.0, [])
    pro.caption_extras(opts, plan, tmp_path, 0)
    assert [w.text for w in plan.words] == ["namaste", "dosto"]
    assert any("not translated" in w for w in plan.warnings)
