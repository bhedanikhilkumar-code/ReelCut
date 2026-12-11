"""Split screen with a background video, manual framing, face and motion tracking."""
import shutil
import subprocess

import pytest

from app.core.models import ClipOut, ClipSpan, Job, JobOptions
from app.services import face_tracker
from app.services.renderer import Fx, build_command, build_filter, render_clip

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


def test_split_with_background_video_command(tmp_path):
    cmd = build_command(tmp_path / "i.mp4", tmp_path / "o.mp4", 0, 5, None, layout="split",
                        fx=Fx(split_video=tmp_path / "game.mp4"))
    g = cmd[cmd.index("-filter_complex") + 1]
    assert str(tmp_path / "game.mp4") in cmd and "[1:v]scale=1080:960" in g and "vstack" in g


def test_split_without_video_shows_full_frame():
    assert "pad=1080:960" in build_filter(None, "9:16", "split")


def test_smooth_limits_jumps():
    pts = face_tracker._smooth([(0, .2), (0.5, .9), (1, .2), (1.5, .8), (2, .8)])
    assert all(abs(b[1] - a[1]) <= 0.1201 for a, b in zip(pts, pts[1:]))


def test_manual_crop_x_in_models():
    assert ClipSpan(start=0, end=3, crop_x=0.2).crop_x == 0.2
    with pytest.raises(ValueError):
        ClipSpan(start=0, end=3, crop_x=2)
    assert JobOptions(layout="motion").layout == "motion"


def test_framing_manual_wins(tmp_path, monkeypatch):
    from app import pipeline

    job = Job(id="x", source="s", options=JobOptions(layout="track"))
    clip = ClipOut(index=0, start=0, end=3, score=0, text="", crop_x=0.25)
    assert pipeline._framing(job, job.options, clip) == ("crop", 0.25, [])


@needs_ffmpeg
def test_motion_track_follows_moving_box(tmp_path):
    src = tmp_path / "m.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    "color=c=black:s=640x360:d=4:r=25[bg];color=c=white:s=60x60:r=25[fg];"
                    "[bg][fg]overlay=x='40+t*120':y=140:shortest=1", "-pix_fmt", "yuv420p", str(src)], check=True)
    pts = face_tracker.track(src, 0, 4, step=1.0, mode="motion")
    assert len(pts) >= 3 and pts[-1][1] > pts[0][1]


@needs_ffmpeg
def test_split_render_with_game_video(tmp_path):
    src, game = tmp_path / "s.mp4", tmp_path / "g.mp4"
    for p, c in ((src, "testsrc"), (game, "mandelbrot")):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"{c}=size=320x240:rate=25",
                        "-t", "2", str(p)], check=True)
    out = render_clip(src, tmp_path / "o.mp4", 0, 2, None, layout="split", fx=Fx(split_video=game, track=[(0, .3), (1, .6)]))
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                               capture_output=True, text=True).stdout)
    assert 1.8 < dur < 2.3


def test_square_frame_layout():
    g = build_filter(None, "9:16", "square", 0.4)
    assert "crop=1080:1080" in g and "overlay=0:(H-h)/2" in g
    assert JobOptions(layout="square").layout == "square"


@needs_ffmpeg
def test_square_render(tmp_path):
    src = tmp_path / "s.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=25:duration=1", str(src)], check=True)
    assert render_clip(src, tmp_path / "o.mp4", 0, 1, None, layout="square").exists()
