"""Thumbnail per clip: pick the sharpest well-lit frame (faces preferred) and add the title on top."""
from __future__ import annotations

from pathlib import Path
from typing import cast

from app.services import proc
from app.services.captions import DEFAULT_FONT, _escape_text_free, ass_colour


def best_time(video: Path, start: float, end: float, samples: int = 12) -> float:
    """Clip-relative second of the best frame (0.3 of the way in when OpenCV can't read the file)."""
    fallback = (end - start) * 0.3
    try:
        import cv2
    except ImportError:
        return fallback
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        return fallback
    from app.services.face_tracker import haar_file

    cascade = cv2.CascadeClassifier(haar_file()) \
        if hasattr(cv2, "CascadeClassifier") else None
    best, best_t = -1.0, fallback
    try:
        for i in range(samples):
            t = (end - start) * (i + 0.5) / samples
            cap.set(cv2.CAP_PROP_POS_MSEC, (start + t) * 1000)
            ok, frame = cap.read()
            if not ok:
                continue
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
            light = 1.0 - abs(float(gray.mean()) - 125) / 125
            faces = len(cascade.detectMultiScale(gray, 1.1, 5, minSize=(40, 40))) if cascade is not None else 0
            score = sharp * (0.4 + light) * (1.8 if faces else 1.0)
            if score > best:
                best, best_t = score, t
    finally:
        cap.release()
    return round(best_t, 3)


def title_ass(title: str, w: int, h: int, colour: str | None = None, font: str = DEFAULT_FONT) -> str:
    size = int(w * 0.085)
    band = ass_colour(colour, "&H00000000").replace("&H00", "&H20")
    return (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: %d\nPlayResY: %d\nWrapStyle: 0\n\n[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding\n"
        "Style: Thumb,%s,%d,&H00FFFFFF,&H00FFFFFF,%s,&H00000000,1,0,0,0,100,100,0,0,3,%d,0,2,60,60,%d,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        "Dialogue: 0,0:00:00.00,0:00:10.00,Thumb,,0,0,0,,%s\n"
    ) % (w, h, font, size, band, int(size * 0.35), int(h * 0.12), _escape_text_free(title).upper())


def make_thumbnail(source: Path, out: Path, at: float, size: tuple[int, int], title: str | None,
                   aspect: str = "9:16", layout: str = "card", crop_x: float = 0.5, colour: str | None = None) -> Path:
    """One frame of the source at ``at`` seconds, framed like the clip, with the title burned in."""
    from app.services.renderer import AspectRatio, Layout, build_filter

    w, h = size
    ass = None
    if title:
        ass = out.with_suffix(".ass")
        ass.write_text(title_ass(title, w, h, colour), encoding="utf-8")
    graph = build_filter(ass, cast(AspectRatio, aspect), cast(Layout, "crop" if layout in ("track", "motion") else layout),
                         crop_x, size=size)
    proc.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{at:.3f}", "-i", str(source), "-frames:v", "1",
                    "-filter_complex", graph, "-map", "[v]", "-q:v", "3", str(out)], check=True)
    if ass is not None:
        ass.unlink(missing_ok=True)
    return out
