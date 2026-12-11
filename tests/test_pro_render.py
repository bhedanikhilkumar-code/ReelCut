"""Pro render engine: sizes, frame rate and the optional effects chain."""
import json
import shutil
import subprocess

import pytest

from app.core.models import JobOptions
from app.services.renderer import Fx, Overlay, build_command, output_size, render_clip, track_expr

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


def make_source(tmp_path, seconds=6):
    src = tmp_path / "src.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc=size=640x360:rate=25:duration={seconds}",
                    "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}", "-shortest", str(src)], check=True)
    return src


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate:format=duration",
                          "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def test_sizes_and_resolution():
    assert output_size("16:9") == (1920, 1080)
    assert output_size("9:16", 1440) == (1440, 2560)
    assert output_size("9:16", 2160) == (2160, 3840)
    assert output_size("4:5", 2160) == (2160, 2700)
    with pytest.raises(ValueError):
        output_size("9:16", 720)


def test_defaults_are_off():
    o = JobOptions()
    assert o.resolution == 1080 and o.fps == 0 and o.aspect == "9:16"


def test_plain_command_unchanged(tmp_path):
    cmd = build_command(tmp_path / "in.mp4", tmp_path / "o.mp4", 1, 5, None)
    assert "-r" not in cmd and cmd[cmd.index("-map") + 3] == "0:a?"


def test_fps_option(tmp_path):
    cmd = build_command(tmp_path / "in.mp4", tmp_path / "o.mp4", 0, 5, None, aspect="16:9", fx=Fx(fps=60, resolution=1440))
    assert cmd[cmd.index("-r") + 1] == "60" and "2560:1440" in " ".join(cmd)


def test_track_expr_is_piecewise():
    e = track_expr([(0, 0.2), (2, 0.8)])
    assert e.startswith("if(lt(t,0.000)") and "0.8000" in e


@needs_ffmpeg
@pytest.mark.parametrize("aspect,layout", [("16:9", "card"), ("9:16", "split"), ("9:16", "crop")])
def test_full_effects_chain_renders(tmp_path, aspect, layout):
    src = make_source(tmp_path)
    logo = tmp_path / "logo.png"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=red:s=200x100", "-frames:v", "1", str(logo)], check=True)
    pop = tmp_path / "pop.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=800:d=0.3", str(pop)], check=True)
    fx = Fx(keep=[(0.5, 2.0), (3.0, 5.5)], fps=30, zoom=[(1, 2)], track=[(0, 0.3), (3, 0.7)],
            overlays=[Overlay(logo, position="tr", width=0.15, opacity=0.8), Overlay(logo, 1, 2, "center", 0.4)],
            progress_bar="FFD400", fade=0.3, bleeps=[(1.2, 1.5)], clean_audio=True, sfx=[(pop, 1.0)])
    out = render_clip(src, tmp_path / "o.mp4", 0.5, 5.5, None, aspect=aspect, layout=layout, music=pop, fx=fx)
    info = probe(out)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    assert (v["width"], v["height"]) == output_size(aspect)
    assert v["r_frame_rate"] == "30/1"
    assert any(s["codec_type"] == "audio" for s in info["streams"])
    assert abs(float(info["format"]["duration"]) - 4.0) < 0.15
