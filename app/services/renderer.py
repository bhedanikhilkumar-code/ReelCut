"""Render a clip with FFmpeg in 9:16, 4:5, 1:1 or 16:9, with captions burned in.

Layouts:
- ``card``: blurred full-frame background with the original centred (nothing cropped)
- ``crop``: fill the frame, cropping around ``crop_x`` (0..1 centre of interest, e.g. a face)
- ``split``: top half follows the speaker, bottom half shows the whole frame (screen share, gameplay)

Pro effects (all optional, see :class:`Fx`): jump cuts (keep ranges), tracking crop, auto-zoom,
image/video overlays and logo, progress bar, fades, censor bleeps, clean audio, sound effects,
higher resolution and frame rate. ``Fx()`` with no arguments renders exactly like before.
"""
from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from app.core.config import settings
from app.services import proc

AspectRatio = Literal["9:16", "4:5", "1:1", "16:9"]
Layout = Literal["card", "crop", "split", "square"]

SIZES: dict[str, tuple[int, int]] = {
    "9:16": (1080, 1920), "4:5": (1080, 1350), "1:1": (1080, 1080), "16:9": (1920, 1080),
}
RESOLUTIONS = (1080, 1440, 2160)

# Where an overlay or logo sits; W/H are the frame, w/h the overlay, 40 px margin.
POSITIONS: dict[str, tuple[str, str]] = {
    "tl": ("40", "40"), "tr": ("W-w-40", "40"), "bl": ("40", "H-h-40"), "br": ("W-w-40", "H-h-40"),
    "top": ("(W-w)/2", "H*0.12"), "center": ("(W-w)/2", "(H-h)/2"), "bottom": ("(W-w)/2", "H*0.62"),
}
CLEAN_AUDIO = "highpass=f=80,lowpass=f=12000,afftdn=nf=-25,loudnorm=I=-14:TP=-1.5:LRA=11"


class RenderError(RuntimeError):
    pass


@dataclass
class Overlay:
    """A picture, GIF or video shown on top of the clip between ``start`` and ``end`` (output seconds)."""

    path: Path
    start: float = 0.0
    end: float = 1e9
    position: str = "top"
    width: float = 0.5  # fraction of the frame width
    opacity: float = 1.0
    video: bool = False


@dataclass
class Fx:
    keep: list[tuple[float, float]] | None = None  # source ranges to keep (jump cuts); None = whole clip
    resolution: int = 1080
    fps: int = 0  # 0 = keep the source frame rate
    zoom: list[tuple[float, float]] = field(default_factory=list)  # output ranges to punch in
    zoom_amount: float = 0.15
    track: list[tuple[float, float]] = field(default_factory=list)  # (output t, x 0..1) samples for crop
    overlays: list[Overlay] = field(default_factory=list)
    progress_bar: str | None = None  # hex colour like "FFD400"
    fade: float = 0.0  # seconds of fade in / out
    bleeps: list[tuple[float, float]] = field(default_factory=list)  # output ranges to bleep
    clean_audio: bool = False
    sfx: list[tuple[Path, float]] = field(default_factory=list)  # (sound file, output t)
    split_video: Path | None = None  # gameplay / background video for the bottom of the split layout
    enhance: bool = False  # Lanczos scaling plus a light unsharp mask
    fontsdir: Path | None = None

    def duration(self, start: float, end: float) -> float:
        if self.keep:
            return sum(b - a for a, b in self.keep)
        return end - start


def output_size(aspect: AspectRatio, resolution: int = 1080) -> tuple[int, int]:
    if aspect not in SIZES:
        raise ValueError(f"Unsupported aspect ratio {aspect}")
    w, h = SIZES[aspect]
    if resolution == 1080:
        return w, h
    if resolution not in RESOLUTIONS:
        raise ValueError(f"Unsupported resolution {resolution}")
    f = resolution / 1080
    return int(w * f) // 2 * 2, int(h * f) // 2 * 2


def _escape_filter_path(path: Path) -> str:
    return str(path).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def _between(ranges, var: str = "t") -> str:
    return "+".join(f"between({var},{a:.3f},{b:.3f})" for a, b in ranges) or "0"


def track_expr(samples: list[tuple[float, float]]) -> str:
    """Piecewise-linear x(t) (0..1) through ``samples`` as an FFmpeg expression."""
    pts = sorted(samples)
    if not pts:
        return "0.5"
    expr = f"{pts[-1][1]:.4f}"
    for (t0, x0), (t1, x1) in reversed(list(zip(pts, pts[1:]))):
        slope = (x1 - x0) / max(t1 - t0, 1e-3)
        expr = f"if(lt(t,{t1:.3f}),{x0:.4f}+({slope:.5f})*(t-{t0:.3f}),{expr})"
    return f"if(lt(t,{pts[0][0]:.3f}),{pts[0][1]:.4f},{expr})"


def build_filter(
    subtitles: Path | None,
    aspect: AspectRatio = "9:16",
    layout: Layout = "card",
    crop_x: float = 0.5,
    *,
    src: str = "[0:v]",
    size: tuple[int, int] | None = None,
    fx: Fx | None = None,
    bottom: str | None = None,
) -> str:
    w, h = size or output_size(aspect)
    fx = fx or Fx()
    cx = min(max(crop_x, 0.0), 1.0)
    xexpr = track_expr(fx.track) if fx.track else f"{cx:.4f}"
    if layout == "card":
        graph = (
            f"{src}split=2[bg][fg];"
            f"[bg]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},boxblur=20:2[bgb];"
            f"[fg]scale={w}:{h}:force_original_aspect_ratio=decrease[fgs];"
            f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2,setsar=1"
        )
    elif layout == "crop":
        graph = (
            f"{src}scale={w}:{h}:force_original_aspect_ratio=increase,"
            f"crop={w}:{h}:x='max(0,min(iw-{w},iw*({xexpr})-{w}/2))':y='(ih-{h})/2',setsar=1"
        )
    elif layout == "square":
        # landscape video in a centred square over a blurred copy; title above it, captions below
        graph = (
            f"{src}split=2[bg][fg];"
            f"[bg]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},boxblur=20:2[bgb];"
            f"[fg]scale={w}:{w}:force_original_aspect_ratio=increase,"
            f"crop={w}:{w}:x='max(0,min(iw-{w},iw*({xexpr})-{w}/2))':y='(ih-{w})/2'[sq];"
            f"[bgb][sq]overlay=0:(H-h)/2,setsar=1"
        )
    elif layout == "split":
        half = h // 2 // 2 * 2
        lower = (f"{bottom}scale={w}:{h - half}:force_original_aspect_ratio=increase,crop={w}:{h - half}[b1];"
                 if bottom else
                 f"[bot]scale={w}:{h - half}:force_original_aspect_ratio=decrease,"
                 f"pad={w}:{h - half}:(ow-iw)/2:(oh-ih)/2:color=black[b1];")
        graph = (
            (f"{src}null[top];" if bottom else f"{src}split=2[top][bot];") +
            f"[top]scale={w}:{half}:force_original_aspect_ratio=increase,"
            f"crop={w}:{half}:x='max(0,min(iw-{w},iw*({xexpr})-{w}/2))':y='(ih-{half})/2'[t1];"
            + lower +
            "[t1][b1]vstack=inputs=2:shortest=1,setsar=1"
        )
    else:
        raise ValueError(f"Unknown layout {layout}")
    if fx.zoom:
        z = f"(1+{fx.zoom_amount:.3f}*min(1,{_between(fx.zoom)}))"
        graph += (f",scale=w='trunc({w}*{z}/2)*2':h='trunc({h}*{z}/2)*2':eval=frame,"
                  f"crop={w}:{h}:(iw-{w})/2:(ih-{h})/2")
    if fx.enhance:
        graph = graph.replace(":force_original_aspect_ratio=", ":flags=lanczos:force_original_aspect_ratio=")
        graph += ",unsharp=5:5:0.7:5:5:0.0"
    if subtitles is not None:
        graph += f",subtitles='{_escape_filter_path(subtitles)}'"
        if fx.fontsdir is not None:
            graph += f":fontsdir='{_escape_filter_path(fx.fontsdir)}'"
    return graph + "[v]"


def build_audio_filter(music_volume: float = 0.12, has_voice: bool = True, voice: str = "[0:a]",
                       music: str = "[1:a]") -> str:
    """Mix a looping music bed under the voice and duck it while someone talks."""
    if not has_voice:
        return f"{music}volume={music_volume:.3f}[a]"
    return (
        f"{voice}asplit=2[voice][key];"
        f"{music}volume={music_volume:.3f}[bed];"
        f"[bed][key]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[ducked];"
        f"[voice][ducked]amix=inputs=2:duration=first:normalize=0[a]"
    )


def has_audio(path: Path) -> bool:
    res = proc.run(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, timeout=settings.probe_timeout,
    )
    return bool(res.stdout.strip())


def build_command(
    source: Path, out: Path, start: float, end: float, subtitles: Path | None,
    aspect: AspectRatio = "9:16", layout: Layout = "card", crop_x: float = 0.5,
    music: Path | None = None, music_volume: float = 0.12, has_voice: bool = True,
    fx: Fx | None = None,
) -> list[str]:
    fx = fx or Fx()
    size = output_size(aspect, fx.resolution)
    w, h = size
    dur = fx.duration(start, end)
    inputs = ["-ss", f"{start:.3f}", "-to", f"{end:.3f}", "-i", str(source)]
    n_in = 1
    parts: list[str] = []
    vsrc, asrc = "[0:v]", "[0:a]" if has_voice else None

    if fx.keep and (len(fx.keep) > 1 or abs(fx.keep[0][0] - start) > 1e-3 or abs(fx.keep[0][1] - end) > 1e-3):
        segs = []
        for i, (a, b) in enumerate(fx.keep):
            a, b = a - start, b - start
            parts.append(f"[0:v]trim=start={a:.3f}:end={b:.3f},setpts=PTS-STARTPTS[v{i}]")
            segs.append(f"[v{i}]")
            if has_voice:
                parts.append(f"[0:a]atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS[a{i}]")
                segs.append(f"[a{i}]")
        k = len(fx.keep)
        if has_voice:
            parts.append(f"{''.join(segs)}concat=n={k}:v=1:a=1[vin][ain]")
            vsrc, asrc = "[vin]", "[ain]"
        else:
            parts.append(f"{''.join(segs)}concat=n={k}:v=1:a=0[vin]")
            vsrc = "[vin]"

    music_label = None
    if music is not None:
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        music_label = f"[{n_in}:a]"
        n_in += 1

    bottom = None
    if layout == "split" and fx.split_video is not None:
        inputs += ["-stream_loop", "-1", "-i", str(fx.split_video)]
        bottom = f"[{n_in}:v]"
        n_in += 1
    vgraph = build_filter(subtitles, aspect, layout, crop_x, src=vsrc, size=size, fx=fx, bottom=bottom)
    if fx.overlays or fx.progress_bar or fx.fade:
        vgraph = vgraph[: -len("[v]")] + "[base]"
        cur = "[base]"
        for i, ov in enumerate(fx.overlays):
            gif = Path(ov.path).suffix.lower() == ".gif"
            loop = ["-ignore_loop", "0"] if gif else ["-stream_loop", "-1"] if ov.video else ["-loop", "1"]
            inputs += loop + ["-i", str(ov.path)]
            x, y = POSITIONS.get(ov.position, POSITIONS["top"])
            ow = max(int(w * ov.width) // 2 * 2, 2)
            alpha = f",colorchannelmixer=aa={ov.opacity:.2f}" if ov.opacity < 1 else ""
            vgraph += f";[{n_in}:v]scale={ow}:-2,format=rgba{alpha}[ov{i}]"
            vgraph += (f";{cur}[ov{i}]overlay=x={x}:y={y}:shortest=0:eof_action=pass:"
                       f"enable='between(t,{ov.start:.3f},{min(ov.end, dur):.3f})'[o{i}]")
            cur = f"[o{i}]"
            n_in += 1
        if fx.progress_bar:
            bar_h = max(h // 160, 6)
            vgraph += (f";color=c=0x{fx.progress_bar}:s={w}x{bar_h}:d={dur:.3f}[pb];"
                       f"{cur}[pb]overlay=x='-W+W*t/{max(dur, 0.1):.3f}':y=H-{bar_h}:eof_action=pass[pbo]")
            cur = "[pbo]"
        tail = ""
        if fx.fade:
            tail = f"fade=t=in:st=0:d={fx.fade:.2f},fade=t=out:st={max(dur - fx.fade, 0):.3f}:d={fx.fade:.2f}"
        vgraph += f";{cur}{tail or 'null'}[v]"
    parts.append(vgraph)

    # audio
    achain: list[str] = []
    if fx.bleeps:
        achain.append(f"volume=0:enable='{_between(fx.bleeps)}'")
    if fx.clean_audio:
        achain.append(CLEAN_AUDIO)
    if fx.fade:
        achain.append(f"afade=t=in:st=0:d={fx.fade:.2f},afade=t=out:st={max(dur - fx.fade, 0):.3f}:d={fx.fade:.2f}")
    extra = bool(achain or fx.bleeps or fx.sfx or music_label)
    audio_map: list[str] = ["-map", "0:a?"]
    if asrc is not None and (extra or asrc != "[0:a]"):
        label = asrc
        if achain:
            parts.append(f"{label}{','.join(achain)}[voice0]")
            label = "[voice0]"
        mix = [label]
        if fx.bleeps:
            parts.append(f"sine=f=1000:sample_rate=48000:d={dur:.3f},volume=0.25:enable='{_between(fx.bleeps)}',"
                         f"volume=0:enable='not({_between(fx.bleeps)})'[beep]")
            mix.append("[beep]")
        for j, (sound, at) in enumerate(fx.sfx):
            inputs += ["-i", str(sound)]
            ms = int(at * 1000)
            parts.append(f"[{n_in}:a]adelay={ms}|{ms},volume=0.6[sfx{j}]")
            mix.append(f"[sfx{j}]")
            n_in += 1
        if len(mix) > 1:
            parts.append(f"{''.join(mix)}amix=inputs={len(mix)}:duration=first:normalize=0[vmix]")
            label = "[vmix]"
        if music_label:
            parts.append(build_audio_filter(music_volume, True, voice=label, music=music_label))
        else:
            parts.append(f"{label}anull[a]")
        audio_map = ["-map", "[a]", "-t", f"{dur:.3f}"]
    elif music_label:
        parts.append(build_audio_filter(music_volume, False, music=music_label))
        audio_map = ["-map", "[a]", "-t", f"{dur:.3f}"]
    elif asrc is None:
        audio_map = []

    rate = ["-r", str(fx.fps)] if fx.fps else []
    return [
        "ffmpeg", "-y", "-loglevel", "error",
        *inputs,
        "-filter_complex", ";".join(parts),
        "-map", "[v]", *audio_map, *rate,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        str(out),
    ]


def render_clip(
    source: Path, out: Path, start: float, end: float, subtitles: Path | None = None,
    aspect: AspectRatio = "9:16", layout: Layout = "card", crop_x: float = 0.5,
    music: Path | None = None, music_volume: float = 0.12, fx: Fx | None = None,
) -> Path:
    if shutil.which("ffmpeg") is None:
        raise RenderError("ffmpeg is not installed or not on PATH")
    out.parent.mkdir(parents=True, exist_ok=True)
    fx = fx or Fx()
    needs_probe = music is not None or fx.keep or fx.bleeps or fx.clean_audio or fx.sfx or fx.fade
    voice = has_audio(source) if needs_probe else True
    cmd = build_command(source, out, start, end, subtitles, aspect, layout, crop_x, music, music_volume, voice, fx)
    try:
        res = proc.run(cmd, capture_output=True, text=True)
    except (proc.ToolMissing, proc.ToolTimeout) as exc:
        out.unlink(missing_ok=True)
        raise RenderError(str(exc)) from exc
    if res.returncode != 0 or not out.exists():
        out.unlink(missing_ok=True)
        raise RenderError(res.stderr.strip() or "ffmpeg failed")
    return out
