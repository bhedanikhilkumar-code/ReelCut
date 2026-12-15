"""Cheap visual clip signals (Pro A5): motion, scene changes and faces, sampled about once a second.

FFmpeg decodes small grey frames (256x144) at a low frame rate, so a one-hour video costs about as much as
decoding it once; OpenCV's bundled Haar cascade looks for faces. No models to download, CPU only.
Used by ``clip_signal`` "visual" (action: motion + cuts) and "faces" (someone on camera).
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from app.services import proc

W, H = 256, 144
MAX_SAMPLES = 1200  # long videos are sampled more sparsely, so memory stays under ~45 MB
SCENE_DIFF = 0.28  # mean grey-level change (0..1) that counts as a hard cut


@dataclass
class VisualSignals:
    step: float  # seconds between samples
    motion: list[float] = field(default_factory=list)  # 0..1, normalised to the video's busiest sample
    scene: list[int] = field(default_factory=list)  # 1 where a hard cut lands just before the sample
    faces: list[int] = field(default_factory=list)  # 1 where a face is visible

    def _span(self, start: float, end: float) -> slice:
        a = int(start / self.step)
        return slice(a, max(int(end / self.step), a + 1))

    def window(self, start: float, end: float) -> tuple[float, float, float]:
        """(mean motion 0..1, cuts per 10 s, share of samples with a face 0..1) in [start, end]."""
        sl = self._span(start, end)
        mot, cuts, faces = self.motion[sl], self.scene[sl], self.faces[sl]
        if not mot:
            return 0.0, 0.0, 0.0
        secs = max(end - start, self.step)
        return float(np.mean(mot)), 10.0 * sum(cuts) / secs, (sum(faces) / len(faces)) if faces else 0.0

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(asdict(self)), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> VisualSignals:
        return cls(**json.loads(path.read_text(encoding="utf-8")))


def window_score(vis: VisualSignals | None, start: float, end: float, signal: str) -> float:
    """Extra selector points (0..8) for a window: ``visual`` = motion and cuts, ``faces`` = on-camera time."""
    if vis is None:
        return 0.0
    motion, cut_rate, face = vis.window(start, end)
    if signal == "visual":
        return round(8.0 * (0.6 * motion + 0.4 * min(1.0, cut_rate / 2.0)), 3)
    if signal == "faces":
        return round(8.0 * face, 3)
    return 0.0


def _duration(video: Path) -> float:
    res = proc.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                   capture_output=True, text=True, timeout=60)
    try:
        return float(res.stdout.strip())
    except ValueError:
        return 0.0


def grey_frames(video: Path, step: float) -> np.ndarray:
    """(n, H, W) uint8 frames, one every ``step`` seconds."""
    res = proc.run(["ffmpeg", "-v", "error", "-i", str(video), "-an", "-sn",
                    "-vf", f"fps=1/{step:.3f},scale={W}:{H},format=gray", "-f", "rawvideo", "-"],
                   capture_output=True, check=True)
    raw = np.frombuffer(res.stdout, dtype=np.uint8)
    n = raw.size // (W * H)
    return raw[: n * W * H].reshape(n, H, W)


def _face_flags(frames: np.ndarray) -> list[int]:
    try:
        import cv2
    except ImportError:
        return [0] * len(frames)
    if not hasattr(cv2, "CascadeClassifier"):  # OpenCV 5 moved Haar cascades out
        return [0] * len(frames)
    from app.services.face_tracker import haar_file

    cascade = cv2.CascadeClassifier(haar_file())
    return [int(len(cascade.detectMultiScale(f, scaleFactor=1.15, minNeighbors=4, minSize=(18, 18))) > 0)
            for f in frames]


def from_frames(frames: np.ndarray, step: float, faces: bool = True) -> VisualSignals:
    if len(frames) == 0:
        return VisualSignals(step=step)
    f = frames.astype(np.int16)
    diffs = [0.0] + [float(np.abs(f[i] - f[i - 1]).mean()) / 255.0 for i in range(1, len(f))]
    peak = max(diffs) or 1.0
    motion = [round(min(d, SCENE_DIFF) / min(peak, SCENE_DIFF), 4) for d in diffs]  # cuts do not flatten motion
    scene = [int(d >= SCENE_DIFF) for d in diffs]
    return VisualSignals(step=step, motion=motion, scene=scene, faces=_face_flags(frames) if faces else [0] * len(f))


def analyse(video: Path, faces: bool = True) -> VisualSignals:
    """Motion, cuts and faces for ``video`` (one sample per second, sparser for very long videos)."""
    dur = _duration(video)
    step = max(1.0, round(dur / MAX_SAMPLES, 2)) if dur else 1.0
    return from_frames(grey_frames(video, step), step, faces)
