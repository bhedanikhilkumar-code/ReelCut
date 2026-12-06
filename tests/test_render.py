import json
import shutil
import subprocess

import pytest

from app.services.captions import build_ass, chunk_words, clip_words, write_ass
from app.services.renderer import HEIGHT, WIDTH, build_command, render_clip
from app.services.transcriber import Segment, Transcript, Word


def sample_transcript():
    words = [Word(i * 0.5, i * 0.5 + 0.4, f"w{i}") for i in range(10)]
    return Transcript("hi", 5.0, [Segment(0, 5, " ".join(w.text for w in words), words)])


def test_clip_words_shifts_to_zero():
    ws = clip_words(sample_transcript(), 1.0, 3.0)
    assert ws[0].start == 0.0 and ws[0].text == "w2"


def test_chunks_and_ass_highlight():
    ws = clip_words(sample_transcript(), 0, 5)
    assert all(len(c) <= 3 for c in chunk_words(ws))
    ass = build_ass(ws)
    assert "PlayResY: 1920" in ass
    assert ass.count("Dialogue:") == len(ws)
    assert "{\\c&H00FFFF&}w0" in ass


def test_command_contains_vertical_filter(tmp_path):
    cmd = build_command(tmp_path / "in.mp4", tmp_path / "out.mp4", 1, 5, tmp_path / "c.ass")
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert f"{WIDTH}:{HEIGHT}" in graph and "subtitles=" in graph


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_render_real_clip(tmp_path):
    src = tmp_path / "src.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=25:duration=4",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=4", "-shortest", str(src)],
        check=True,
    )
    ass = write_ass(clip_words(sample_transcript(), 0, 3), tmp_path / "c.ass")
    out = render_clip(src, tmp_path / "clip.mp4", 0, 3, ass)
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
         "-of", "json", str(out)], capture_output=True, text=True, check=True,
    )
    stream = json.loads(probe.stdout)["streams"][0]
    assert (stream["width"], stream["height"]) == (WIDTH, HEIGHT)
