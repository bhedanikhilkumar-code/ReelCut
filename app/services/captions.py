"""Caption builders: word-by-word ASS subtitles (several styles) and SRT export."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Literal

from app.services.transcriber import Transcript, Word

# Nirmala UI ships with Windows and covers Hindi, Gujarati and Latin text.
DEFAULT_FONT = "Nirmala UI" if sys.platform == "win32" else "Noto Sans"

CaptionStyle = Literal["karaoke", "boxed", "minimal", "hormozi", "beast", "pop", "neon", "single"]
CaptionPosition = Literal["bottom", "middle", "top"]

# Each preset: PrimaryColour, OutlineColour, BackColour, BorderStyle, Outline, Shadow
# plus how the spoken word is highlighted. ASS colours are &HAABBGGRR.
_STYLES: dict[str, dict] = {
    "karaoke": dict(base=("&H00FFFFFF", "&H00000000", "&H64000000", 1, 5, 2), hl="&H00FFFF&"),
    "boxed": dict(base=("&H00FFFFFF", "&H00000000", "&H96000000", 3, 12, 0)),
    "minimal": dict(base=("&H00FFFFFF", "&H00000000", "&H00000000", 1, 2, 0)),
    # Bold all-caps with a yellow word that pops, the popular "podcast clip" look.
    "hormozi": dict(base=("&H00FFFFFF", "&H00000000", "&H80000000", 1, 7, 3), hl="&H00FFFF&", upper=True, scale=115),
    # Heavy all-caps with a green active word.
    "beast": dict(base=("&H00FFFFFF", "&H00000000", "&H00000000", 1, 9, 0), hl="&H3CFF3C&", upper=True, scale=110),
    # Orange active word that grows a little.
    "pop": dict(base=("&H00FFFFFF", "&H00000000", "&H64000000", 1, 6, 2), hl="&H1E8CFF&", scale=120),
    # Soft cyan glow.
    "neon": dict(base=("&H00FFF0B4", "&H00FFC800", "&H00000000", 1, 4, 0), hl="&HFFFFFF&", blur=3),
    # One big word at a time.
    "single": dict(base=("&H00FFFFFF", "&H00000000", "&H64000000", 1, 8, 2), upper=True, words=1),
}
STYLE_NAMES = tuple(_STYLES)
_ALIGN = {"bottom": 2, "middle": 5, "top": 8}

ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font},{size},{primary},&H0000FFFF,{outline_c},{back},1,0,0,0,100,100,0,0,{border},{outline},{shadow},{align},60,60,{margin_v},1
Style: Title,{font},{title_size},&H00FFFFFF,&H00FFFFFF,&H00000000,&HB4000000,1,0,0,0,100,100,0,0,3,18,0,8,60,60,{title_margin},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def _ts(seconds: float) -> str:
    seconds = max(seconds, 0.0)
    h = int(seconds // 3600)
    m = int(seconds % 3600 // 60)
    s = seconds % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _srt_ts(seconds: float) -> str:
    ms = int(round(max(seconds, 0.0) * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def clip_words(transcript: Transcript, start: float, end: float) -> list[Word]:
    """Words inside [start, end], shifted so the clip starts at 0."""
    out: list[Word] = []
    for seg in transcript.segments:
        for w in seg.words:
            if w.start >= start and w.end <= end:
                out.append(Word(start=w.start - start, end=w.end - start, text=w.text))
    return out


def romanize_words(words: list[Word]) -> list[Word]:
    """Copy of ``words`` with Hindi/Gujarati text written in Roman letters."""
    from app.services.transliterate import romanize

    return [Word(start=w.start, end=w.end, text=romanize(w.text)) for w in words]


def chunk_words(words: list[Word], max_words: int = 3) -> list[list[Word]]:
    chunks: list[list[Word]] = []
    for w in words:
        if not chunks or len(chunks[-1]) >= max_words or w.start - chunks[-1][-1].end > 0.6:
            chunks.append([])
        chunks[-1].append(w)
    return chunks


def build_ass(
    words: list[Word],
    *,
    width: int = 1080,
    height: int = 1920,
    style: CaptionStyle = "karaoke",
    position: CaptionPosition = "bottom",
    font: str = DEFAULT_FONT,
    font_size: int = 78,
    max_words: int = 3,
    title: str | None = None,
    title_seconds: float = 3.0,
) -> str:
    """Return an ASS document. Styles with a highlight colour light up the spoken word."""
    spec = _STYLES[style]
    primary, outline_c, back, border, outline, shadow = spec["base"]
    hl, upper, scale, blur = spec.get("hl"), spec.get("upper", False), spec.get("scale"), spec.get("blur")
    max_words = spec.get("words", max_words)
    margin_v = int(height * 0.2) if position == "bottom" else int(height * 0.08)
    header = ASS_HEADER.format(
        w=width, h=height, font=font, size=font_size, primary=primary, outline_c=outline_c,
        back=back, border=border, outline=outline, shadow=shadow, align=_ALIGN[position],
        margin_v=margin_v, title_size=int(font_size * 0.85), title_margin=int(height * 0.07),
    )
    lead = "{\\blur%d}" % blur if blur else ""
    lines = [header]
    if title:
        lines.append(f"Dialogue: 1,{_ts(0)},{_ts(title_seconds)},Title,,0,0,0,,{title}")

    def word(w: Word) -> str:
        return w.text.upper() if upper else w.text

    for chunk in chunk_words(words, max_words):
        if hl:
            for i, active in enumerate(chunk):
                end = chunk[i + 1].start if i + 1 < len(chunk) else active.end
                on = "{\\c%s%s}" % (hl, "\\fscx%d\\fscy%d" % (scale, scale) if scale else "")
                off = "{\\c&H%s&%s}" % (primary[4:], "\\fscx100\\fscy100" if scale else "")
                parts = [on + word(w) + off if w is active else word(w) for w in chunk]
                lines.append(f"Dialogue: 0,{_ts(active.start)},{_ts(end)},Default,,0,0,0,,{lead}{' '.join(parts)}")
        else:
            text = " ".join(word(w) for w in chunk)
            lines.append(f"Dialogue: 0,{_ts(chunk[0].start)},{_ts(chunk[-1].end)},Default,,0,0,0,,{lead}{text}")
    return "\n".join(lines) + "\n"


def write_ass(words: list[Word], path: Path, **kwargs) -> Path:
    path.write_text(build_ass(words, **kwargs), encoding="utf-8")
    return path


def build_srt(words: list[Word], max_words: int = 6) -> str:
    blocks = []
    for i, chunk in enumerate(chunk_words(words, max_words), start=1):
        text = " ".join(w.text for w in chunk)
        blocks.append(f"{i}\n{_srt_ts(chunk[0].start)} --> {_srt_ts(chunk[-1].end)}\n{text}\n")
    return "\n".join(blocks)


def write_srt(words: list[Word], path: Path, **kwargs) -> Path:
    path.write_text(build_srt(words, **kwargs), encoding="utf-8")
    return path
