"""Intro / outro cards and joining them to a rendered clip."""
from __future__ import annotations

import subprocess
from pathlib import Path

from app.services.captions import DEFAULT_FONT
from app.services.captions import _escape_text_free as _txt


def card_ass(text: str, w: int, h: int, font: str = DEFAULT_FONT) -> str:
    size = int(min(w, h) * 0.08)
    return (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: %d\nPlayResY: %d\nWrapStyle: 0\n\n[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding\n"
        "Style: Card,%s,%d,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,0,0,5,80,80,0,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        "Dialogue: 0,0:00:00.00,0:01:00.00,Card,,0,0,0,,{\\fad(200,200)}%s\n"
    ) % (w, h, font, size, _txt(text))


def make_card(text: str, out: Path, size: tuple[int, int], seconds: float = 1.6, colour: str = "111111",
              font: str = DEFAULT_FONT, fontsdir: Path | None = None) -> Path:
    from app.services.renderer import _escape_filter_path

    w, h = size
    ass = out.with_suffix(".ass")
    ass.write_text(card_ass(text, w, h, font), encoding="utf-8")
    sub = f"subtitles='{_escape_filter_path(ass)}'" + (f":fontsdir='{_escape_filter_path(fontsdir)}'" if fontsdir else "")
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c=0x{colour.lstrip('#')}:s={w}x{h}:d={seconds}:r=30",
        "-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo:d={seconds}", "-vf", sub, "-shortest",
        "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(out)], check=True)
    return out


def join(parts: list[Path], out: Path, size: tuple[int, int], fps: int = 30) -> Path:
    """Concatenate clips (re-encoded to one size, frame rate and audio format)."""
    from app.services.renderer import has_audio

    w, h = size
    audio = all(has_audio(p) for p in parts)
    ins, chains, labels = [], [], ""
    for i, p in enumerate(parts):
        ins += ["-i", str(p)]
        chains.append(f"[{i}:v]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,"
                      f"setsar=1,fps={fps},format=yuv420p[v{i}]")
        labels += f"[v{i}]"
        if audio:
            chains.append(f"[{i}:a]aformat=sample_rates=48000:channel_layouts=stereo[a{i}]")
            labels += f"[a{i}]"
    graph = ";".join(chains) + f";{labels}concat=n={len(parts)}:v=1:a={int(audio)}[v]" + ("[a]" if audio else "")
    amap = ["-map", "[a]"] if audio else []
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *ins, "-filter_complex", graph, "-map", "[v]", *amap,
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-c:a", "aac", "-movflags", "+faststart",
                    str(out)], check=True)
    return out
