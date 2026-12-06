import shutil
import subprocess

import pytest

from app.services.audio import extract_wav, loudness_per_second, window_energy
from app.services.selector import select_clips
from app.services.transcriber import Segment, Transcript


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_loudness_follows_volume(tmp_path):
    src = tmp_path / "a.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
         "sine=frequency=300:duration=4,volume='if(lt(t,2),0.05,1)':eval=frame", str(src)],
        check=True,
    )
    energy = loudness_per_second(extract_wav(src, tmp_path / "a.wav"))
    assert len(energy) == 4
    assert energy[3] > energy[0]


def test_window_energy():
    assert window_energy([0.0, 1.0, 1.0, 0.0], 1, 3) == 1.0
    assert window_energy([], 0, 5) == 0.0


def test_energy_breaks_ties():
    segs = [Segment(i * 10.0, (i + 1) * 10.0, "normal baat cheet") for i in range(6)]
    t = Transcript("hi", 60, segs)
    energy = [0.1] * 30 + [1.0] * 30
    clip = select_clips(t, count=1, min_len=20, max_len=20, energy=energy)[0]
    assert clip.start >= 30
