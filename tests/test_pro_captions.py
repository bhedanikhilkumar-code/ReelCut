"""Censor, vocabulary, colours, animation, fonts, emoji, keyword highlight and text overlays."""
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.models import JobOptions, TextOverlay
from app.services import censor, emoji, fonts, pro, vocab
from app.services.captions import ass_colour, build_ass
from app.services.transcriber import Segment, Transcript, Word

WORDS = [Word(0, .4, "This"), Word(.5, .9, "fucking"), Word(1, 1.4, "money"), Word(1.5, 1.9, "secret"), Word(2, 2.4, "reel"), Word(2.5, 2.9, "cut")]


def test_censor_masks_and_bleeps():
    out, bleeps = censor.apply(WORDS, ["secret"])
    assert out[1].text == "f******" and out[3].text == "s*****" and bleeps == [(.5, .9), (1.5, 1.9)]
    assert censor.mask("shit!") == "s***!" and censor.is_bad("चूतिया", censor.word_list())


def test_vocabulary_prompt_and_fixes():
    entries = ["ReelCut", "reel cut=ReelCut", "atmiya=Atmiya"]
    assert vocab.prompt(entries) == "ReelCut, Atmiya"
    t = Transcript("en", 3, [Segment(0, 3, "I use reel cut at atmiya", [Word(0, 1, "atmiya")])])
    vocab.fix_transcript(t, entries)
    assert t.segments[0].text == "I use ReelCut at Atmiya" and t.segments[0].words[0].text == "Atmiya"


def test_colours_animation_keywords_overlays():
    assert ass_colour("#FF8800", "x") == "&H000088FF" and ass_colour("", "x") == "x"
    ass = build_ass(WORDS, color="#FF0000", highlight="#00FF00", anim="pop", keywords={"money"},
                    overlays=[{"text": "Part 2", "start": 0, "end": 2, "position": "top"}])
    assert "&H000000FF" in ass and "{\\c&H00FF00&}" in ass and "\\t(0,120" in ass
    assert "Overlay,,0,0,0,,{\\pos(540,345)" in ass and "Part 2" in ass
    plain = build_ass(WORDS)
    assert "\\t(" not in plain and "Overlay,," not in plain.split("[Events]")[1]


def test_emoji_pick_and_keywords():
    picks = emoji.pick(WORDS)
    assert picks == {2: "💰"}  # 'secret' is 1.5 s later, inside the 2.5 s spacing
    assert {"money", "secret"} <= emoji.keywords(WORDS)


def test_caption_extras_all_off(tmp_path):
    plan = pro.plan_clip(JobOptions(), WORDS, 0, 3)
    assert pro.caption_extras(JobOptions(), plan, tmp_path, 0) == {} and not plan.fx.overlays


def test_caption_extras_on(tmp_path):
    opts = JobOptions(censor=True, auto_emoji=True, keyword_highlight=True, caption_color="#ffffff", caption_anim="fade",
                      text_overlays=[TextOverlay(text="Hi", start=0, end=1)], vocabulary=["reel=Reel"])
    plan = pro.plan_clip(opts, WORDS, 0, 3)
    kw = pro.caption_extras(opts, plan, tmp_path, 0)
    assert plan.words[1].text == "f******" and plan.fx.bleeps and kw["anim"] == "fade" and kw["overlays"][0]["text"] == "Hi"
    assert plan.words[4].text == "Reel"
    assert plan.fx.overlays or kw.get("emojis")  # colour PNG when Pillow + emoji font exist, else inline


def test_font_upload_and_family(tmp_path, monkeypatch):
    from app.core.config import settings
    from app.main import app

    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    src = next(iter(Path("/usr/share/fonts").rglob("*.ttf")), None) if Path("/usr/share/fonts").exists() else None
    c = TestClient(app)
    assert c.post("/fonts", files={"file": ("x.ttf", b"nope")}).status_code == 422
    assert c.post("/fonts", files={"file": ("x.txt", b"nope")}).status_code == 422
    if src is None:
        pytest.skip("no system font to upload")
    r = c.post("/fonts", files={"file": ("brand.ttf", src.read_bytes())})
    assert r.status_code == 201 and r.json()["family"] == fonts.family_name(src)
    assert c.get("/fonts").json() == ["brand.ttf"]
    opts = JobOptions(caption_font="brand.ttf")
    plan = pro.plan_clip(opts, WORDS, 0, 3)
    kw = pro.caption_extras(opts, plan, tmp_path, 0)
    assert kw["font"] == r.json()["family"] and plan.fx.fontsdir == fonts.fonts_dir()


def test_bad_colour_rejected():
    with pytest.raises(ValueError):
        JobOptions(caption_color="red")


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_styled_ass_renders(tmp_path):
    from app.services.captions import write_ass
    from app.services.renderer import render_clip

    src = tmp_path / "s.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25:duration=3",
                    "-f", "lavfi", "-i", "sine=d=3", "-shortest", str(src)], check=True)
    ass = write_ass(WORDS, tmp_path / "c.ass", anim="bounce", keywords={"money"}, emojis={2: "💰"}, emoji_font=emoji.FONT_NAME,
                    overlays=[{"text": "Hello", "start": 0, "end": 2}])
    assert render_clip(src, tmp_path / "o.mp4", 0, 3, ass).exists()
