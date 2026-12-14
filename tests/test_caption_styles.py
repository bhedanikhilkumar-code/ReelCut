from app.services.captions import STYLE_NAMES, build_ass
from app.services.transcriber import Word

WORDS = [Word(start=0.0, end=0.4, text="namaste"), Word(start=0.4, end=0.8, text="dosto"), Word(start=0.8, end=1.2, text="aaj")]


def test_every_style_builds():
    for name in STYLE_NAMES:
        ass = build_ass(WORDS, style=name)
        assert "Dialogue:" in ass, name


def test_hormozi_is_upper_case_with_yellow_pop():
    ass = build_ass(WORDS, style="hormozi")
    assert "NAMASTE" in ass and "namaste" not in ass
    assert "\\c&H00FFFF&\\fscx115\\fscy115" in ass


def test_single_shows_one_word_per_line():
    events = [ln for ln in build_ass(WORDS, style="single").splitlines() if ln.startswith("Dialogue: 0")]
    assert len(events) == 3


def test_neon_glow():
    assert "{\\blur3}" in build_ass(WORDS, style="neon")


def test_api_accepts_new_style():
    from app.core.models import JobOptions
    assert JobOptions(caption_style="beast").caption_style == "beast"
