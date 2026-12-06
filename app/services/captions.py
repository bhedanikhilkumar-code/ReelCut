"""Build word-by-word karaoke-style ASS subtitles for a clip."""
from __future__ import annotations

from pathlib import Path

from app.services.transcriber import Transcript, Word

ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font},78,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,1,0,0,0,100,100,0,0,1,5,2,2,80,80,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def _ts(seconds: float) -> str:
    seconds = max(seconds, 0.0)
    h = int(seconds // 3600)
    m = int(seconds % 3600 // 60)
    s = seconds % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def clip_words(transcript: Transcript, start: float, end: float) -> list[Word]:
    """Words inside [start, end], shifted so the clip starts at 0."""
    out: list[Word] = []
    for seg in transcript.segments:
        for w in seg.words:
            if w.start >= start and w.end <= end:
                out.append(Word(start=w.start - start, end=w.end - start, text=w.text))
    return out


def chunk_words(words: list[Word], max_words: int = 3) -> list[list[Word]]:
    chunks: list[list[Word]] = []
    for w in words:
        if not chunks or len(chunks[-1]) >= max_words or w.start - chunks[-1][-1].end > 0.6:
            chunks.append([])
        chunks[-1].append(w)
    return chunks


def build_ass(words: list[Word], font: str = "Noto Sans", margin_v: int = 420, max_words: int = 3) -> str:
    """Return an ASS document; the current word is highlighted yellow."""
    lines = [ASS_HEADER.format(font=font, margin_v=margin_v)]
    for chunk in chunk_words(words, max_words):
        for i, active in enumerate(chunk):
            end = chunk[i + 1].start if i + 1 < len(chunk) else active.end
            parts = [
                "{\\c&H00FFFF&}" + w.text + "{\\c&HFFFFFF&}" if w is active else w.text
                for w in chunk
            ]
            lines.append(f"Dialogue: 0,{_ts(active.start)},{_ts(end)},Default,,0,0,0,,{' '.join(parts)}")
    return "\n".join(lines) + "\n"


def write_ass(words: list[Word], path: Path, **kwargs) -> Path:
    path.write_text(build_ass(words, **kwargs), encoding="utf-8")
    return path
