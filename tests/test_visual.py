"""Pro A5: visual clip signals (motion, scene changes, faces) with FFmpeg + OpenCV heuristics."""
import shutil
import subprocess

import numpy as np
import pytest

from app.core import store
from app.core.config import settings
from app.core.models import JobOptions
from app.services import visual
from app.services.selector import select_clips
from app.services.transcriber import Segment, Transcript

HAS_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def transcript():
    same = "we keep talking about the plan and the next steps for this little project of ours"
    return Transcript("en", 80, [Segment(i * 20, (i + 1) * 20, same) for i in range(4)])


def frames(kind: str, n: int) -> np.ndarray:
    rng = np.random.default_rng(1)
    if kind == "still":
        return np.full((n, visual.H, visual.W), 120, np.uint8)
    if kind == "cuts":  # a new flat shot every sample
        return np.stack([np.full((visual.H, visual.W), 30 if i % 2 else 220, np.uint8) for i in range(n)])
    base = rng.integers(0, 255, (visual.H, visual.W), dtype=np.uint8)  # moving texture
    return np.stack([np.roll(base, i * 9, axis=1) for i in range(n)])


def test_from_frames_motion_and_cuts():
    vis = visual.from_frames(np.concatenate([frames("still", 20), frames("cuts", 20)]), 1.0, faces=False)
    assert len(vis.motion) == len(vis.scene) == len(vis.faces) == 40
    assert max(vis.motion[:20]) == 0 and min(vis.motion[21:]) > 0.9
    assert sum(vis.scene[:20]) == 0 and sum(vis.scene[21:]) == 19
    m, cuts, face = vis.window(20, 40)
    assert m > 0.9 and cuts == pytest.approx(10.0) and face == 0
    assert visual.from_frames(np.zeros((0, visual.H, visual.W), np.uint8), 1.0).motion == []


def test_window_score_by_signal():
    vis = visual.VisualSignals(step=1.0, motion=[0.0] * 10 + [1.0] * 10, scene=[0] * 20, faces=[1] * 10 + [0] * 10)
    assert visual.window_score(vis, 10, 20, "visual") > visual.window_score(vis, 0, 10, "visual")
    assert visual.window_score(vis, 0, 10, "faces") == 8.0 and visual.window_score(vis, 10, 20, "faces") == 0
    assert visual.window_score(vis, 0, 20, "speech") == 0 and visual.window_score(None, 0, 5, "visual") == 0
    assert vis.window(500, 510) == (0.0, 0.0, 0.0)


def test_selector_follows_visual_signal():
    t = transcript()
    vis = visual.VisualSignals(step=1.0, motion=[0.0] * 60 + [1.0] * 20, scene=[0] * 80, faces=[0] * 20 + [1] * 20 + [0] * 40)
    action = select_clips(t, 1, 15, 25, signal="visual", visual=vis)
    faces = select_clips(t, 1, 15, 25, signal="faces", visual=vis)
    assert action[0].start == 60 and faces[0].start == 20
    assert select_clips(t, 1, 15, 25, signal="speech", visual=vis)[0].start == select_clips(t, 1, 15, 25)[0].start


def test_save_load_roundtrip(tmp_path):
    vis = visual.VisualSignals(step=2.0, motion=[0.5], scene=[1], faces=[0])
    vis.save(tmp_path / "v.json")
    assert visual.VisualSignals.load(tmp_path / "v.json") == vis


def test_face_flags_without_haar(monkeypatch):
    import cv2

    monkeypatch.delattr(cv2, "CascadeClassifier", raising=False)
    assert visual._face_flags(frames("still", 3)) == [0, 0, 0]


def test_pipeline_visual_signals_cache_and_fallback(tmp_path, monkeypatch):
    from app import pipeline

    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    job = store.create("upload:x.mp4", JobOptions(clip_signal="visual"))
    calls = []
    monkeypatch.setattr(visual, "analyse", lambda p, faces=True: calls.append(p) or visual.VisualSignals(1.0, [1.0], [0], [0]))
    assert pipeline.visual_signals(job).motion == [1.0]
    assert pipeline.visual_signals(job).motion == [1.0] and len(calls) == 1  # cached in visual.json
    other = store.create("upload:y.mp4", JobOptions(clip_signal="faces"))

    def boom(*a, **k):
        raise RuntimeError("no video")

    monkeypatch.setattr(visual, "analyse", boom)
    assert pipeline.visual_signals(other) is None


def test_select_uses_visual_only_when_asked(tmp_path, monkeypatch):
    from app import pipeline

    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    seen = []
    monkeypatch.setattr(pipeline, "visual_signals", lambda job: seen.append(job.id) or None)
    pipeline.select(store.create("upload:x.mp4", JobOptions()), transcript(), [])
    assert seen == []
    job = store.create("upload:x.mp4", JobOptions(clip_signal="faces", clips=1, min_len=15, max_len=25))
    pipeline.select(job, transcript(), [])
    assert seen == [job.id]


@pytest.mark.skipif(not HAS_FFMPEG, reason="needs ffmpeg")
def test_analyse_real_video(tmp_path):
    src = tmp_path / "v.mp4"
    # 6 s of a still grey card, then 6 s of colour cuts every second.
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error",
                    "-f", "lavfi", "-i", "color=c=gray:s=320x180:r=10:d=6",
                    "-f", "lavfi", "-i", "color=c=black:s=320x180:r=10:d=6",
                    "-filter_complex", "[1:v]geq=lum='if(mod(floor(T),2),235,16)':cb=128:cr=128[c];[0:v][c]concat=n=2:v=1[v]",
                    "-map", "[v]", "-pix_fmt", "yuv420p", str(src)], check=True)
    vis = visual.analyse(src)
    assert vis.step == 1.0 and 11 <= len(vis.motion) <= 13
    assert sum(vis.scene[:5]) == 0 and sum(vis.scene[7:]) >= 3
    assert visual.window_score(vis, 6, 12, "visual") > visual.window_score(vis, 0, 6, "visual")
