"""Find where the speaker's face sits so the crop layout can follow it."""
from __future__ import annotations

from pathlib import Path
from statistics import median


def face_focus_x(video: Path, start: float, end: float, samples: int = 12) -> float | None:
    """Return the median horizontal face centre (0..1) inside [start, end], or None.

    Uses OpenCV's bundled Haar cascade, sampling ``samples`` frames evenly.
    The biggest face in each frame is taken as the speaker.
    """
    import cv2  # optional heavy dependency

    if not hasattr(cv2, "CascadeClassifier"):  # OpenCV 5 moved Haar cascades out
        return None
    cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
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
