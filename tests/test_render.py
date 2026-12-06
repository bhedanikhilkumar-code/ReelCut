import json
import shutil
import subprocess

import pytest

from app.services.captions import build_ass, build_srt, chunk_words, clip_words, write_ass
from app.services.renderer import SIZES, build_command, build_filter, render_clip
from app.services.transcriber import Segment, Transcript, Word


def sample_transcript():
    words = [Word(i * 0.5, i * 0.5 + 0.4, f"w{i}") for i in range(10)]
    return Transcript("hi", 5.0, [Segment(0, 5, " ".join(w.text for w in words), words)])


def test_clip_words_shifts_to_zero():
    ws = clip_words(sample_transcript(), 1.0, 3.0)
    assert ws[0].start == 0.0 and ws[0].text == "w2"


def test_karaoke_ass_highlight_and_title():
    ws = clip_words(sample_transcript(), 0, 5)
    assert all(len(c) <= 3 for c in chunk_words(ws))
    ass = build_ass(ws, title="Sabse badi galti")
    assert "PlayResY: 1920" in ass
    assert ass.count("Dialogue: 0,") == len(ws)
    assert "{\\c&H00FFFF&}w0" in ass
    assert "Title,,0,0,0,,Sabse badi galti" in ass


@pytest.mark.parametrize("style", ["boxed", "minimal"])
def test_other_styles_one_line_per_chunk(style):
    ws = clip_words(sample_transcript(), 0, 5)
    ass = build_ass(ws, style=style, position="middle", width=1080, height=1080)
    assert ass.count("Dialogue: 0,") == len(chunk_words(ws))
    assert "PlayResY: 1080" in ass


def test_srt_format():
    srt = build_srt(clip_words(sample_transcript(), 0, 5), max_words=5)
    assert srt.startswith("1\n00:00:00,000 --> 00:00:02,400\nw0 w1 w2 w3 w4")


@pytest.mark.parametrize("aspect", list(SIZES))
def test_filters_for_each_aspect(aspect, tmp_path):
    w, h = SIZES[aspect]
    for layout in ("card", "crop"):
        graph = build_filter(tmp_path / "c.ass", aspect, layout, 0.3)
        assert f"{w}:{h}" in graph and "subtitles=" in graph


def test_command_shape(tmp_path):
    cmd = build_command(tmp_path / "in.mp4", tmp_path / "out.mp4", 1, 5, None)
    assert cmd[0] == "ffmpeg" and cmd[-1].endswith("out.mp4")


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
@pytest.mark.parametrize("aspect,layout", [("9:16", "card"), ("1:1", "crop")])
def test_render_real_clip(tmp_path, aspect, layout):
    src = tmp_path / "src.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=25:duration=4",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=4", "-shortest", str(src)],
        check=True,
    )
    w, h = SIZES[aspect]
    ass = write_ass(clip_words(sample_transcript(), 0, 3), tmp_path / "c.ass", width=w, height=h)
    out = render_clip(src, tmp_path / "clip.mp4", 0, 3, ass, aspect=aspect, layout=layout)
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
         "-of", "json", str(out)], capture_output=True, text=True, check=True,
    )
    stream = json.loads(probe.stdout)["streams"][0]
    assert (stream["width"], stream["height"]) == (w, h)
