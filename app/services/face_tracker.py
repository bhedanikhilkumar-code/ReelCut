"""Find where the speaker's face sits so the crop layout can follow it."""
from __future__ import annotations

from pathlib import Path
from statistics import median
from typing import Any, cast

FACE_XML = "haarcascade_frontalface_default.xml"


def haar_file(name: str = FACE_XML) -> str:
    """Path of a Haar cascade bundled with opencv-python (``cv2.data`` is missing from some OpenCV stubs)."""
    import cv2

    return cast(Any, cv2).data.haarcascades + name


def face_focus_x(video: Path, start: float, end: float, samples: int = 12) -> float | None:
    """Return the median horizontal face centre (0..1) inside [start, end], or None.

    Uses OpenCV's bundled Haar cascade, sampling ``samples`` frames evenly.
    The biggest face in each frame is taken as the speaker.
    """
    import cv2  # optional heavy dependency

    if not hasattr(cv2, "CascadeClassifier"):  # OpenCV 5 moved Haar cascades out
        return None
    cascade = cv2.CascadeClassifier(haar_file())
    if not Path(video).exists():
        return None
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        return None
    try:
        centres: list[float] = []
        span = max(end - start, 0.1)
        for i in range(samples):
            t = start + span * (i + 0.5) / samples
            cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
            ok, frame = cap.read()
            if not ok:
                continue
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(40, 40))
            if len(faces) == 0:
                continue
            x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
            centres.append((x + w / 2) / frame.shape[1])
        return round(median(centres), 4) if centres else None
    finally:
        cap.release()


def choose_layout(video: Path, start: float, end: float) -> tuple[str, float]:
    """``("crop", x)`` when a face is found, else ``("card", 0.5)``."""
    try:
        x = face_focus_x(video, start, end)
    except ImportError:
        x = None
    return ("crop", x) if x is not None else ("card", 0.5)


def _smooth(points: list[tuple[float, float]], max_step: float = 0.12) -> list[tuple[float, float]]:
    """Median-of-3 filter, then limit how far the frame may move between samples (no jitter)."""
    if len(points) < 3:
        return points
    xs = [p[1] for p in points]
    med = [xs[0]] + [sorted(xs[i - 1:i + 2])[1] for i in range(1, len(xs) - 1)] + [xs[-1]]
    out = [(points[0][0], med[0])]
    for (t, x) in zip([p[0] for p in points[1:]], med[1:]):
        prev = out[-1][1]
        out.append((t, round(prev + max(-max_step, min(max_step, x - prev)), 4)))
    return out


def track(video: Path, start: float, end: float, step: float = 0.5, mode: str = "face") -> list[tuple[float, float]]:
    """Clip-relative (t, x 0..1) samples following the biggest face (``face``) or the most movement (``motion``)."""
    try:
        import cv2
    except ImportError:
        return []
    if not Path(video).exists():
        return []
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        return []
    cascade = None
    if mode == "face":
        if not hasattr(cv2, "CascadeClassifier"):
            return []
        cascade = cv2.CascadeClassifier(haar_file())
    pts: list[tuple[float, float]] = []
    try:
        t = 0.0
        while start + t < end:
            cap.set(cv2.CAP_PROP_POS_MSEC, (start + t) * 1000)
            ok, frame = cap.read()
            if not ok:
                break
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            width = frame.shape[1]
            if cascade is not None:
                faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(40, 40))
                if len(faces):
                    x, _, w, h = max(faces, key=lambda f: f[2] * f[3])
                    pts.append((round(t, 3), round((x + w / 2) / width, 4)))
            else:
                ok2, nxt = cap.read()
                if ok2:
                    diff = cv2.absdiff(gray, cv2.cvtColor(nxt, cv2.COLOR_BGR2GRAY)) > 25
                    col = diff.sum(axis=0).astype("float64")
                    if col.sum() > diff.size * 0.0005:  # enough movement to follow
                        xs = (col * range(width)).sum() / col.sum()
                        pts.append((round(t, 3), round(float(xs) / width, 4)))
            t += step
    finally:
        cap.release()
    return _smooth(pts)
