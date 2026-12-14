"""Hand clips to a desktop editor: CMX 3600 EDL (Premiere, DaVinci Resolve) and FCPXML (Final Cut, Resolve),
plus a ZIP of everything a job produced."""
from __future__ import annotations

import io
import json
import zipfile
from fractions import Fraction
from pathlib import Path
from xml.sax.saxutils import escape

from app.core.config import settings
from app.services import proc


def probe_fps(video: Path) -> Fraction:
    try:
        out = proc.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate",
                              "-of", "csv=p=0", str(video)], capture_output=True, text=True,
                       timeout=settings.probe_timeout).stdout.strip()
        f = Fraction(out)
        return f if f > 0 else Fraction(25)
    except (ValueError, ZeroDivisionError, OSError, proc.ToolTimeout):
        return Fraction(25)


def _tc(seconds: float, fps: Fraction) -> str:
    base = round(float(fps))
    frames = int(round(seconds * float(fps)))
    f, s = frames % base, frames // base
    return f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}:{f:02d}"


def edl(title: str, clips: list[tuple[float, float, str]], fps: Fraction, reel: str = "AX") -> str:
    """CMX 3600 EDL: each clip placed one after another on the timeline (non-drop frame)."""
    lines = [f"TITLE: {title[:60] or 'ReelCut'}", "FCM: NON-DROP FRAME", ""]
    rec = 3600.0  # timelines usually start at 01:00:00:00
    for i, (a, b, name) in enumerate(clips, start=1):
        dur = b - a
        lines.append(f"{i:03d}  {reel:<8} V     C        {_tc(a, fps)} {_tc(b, fps)} {_tc(rec, fps)} {_tc(rec + dur, fps)}")
        lines.append(f"* FROM CLIP NAME: {name}")
        lines.append("")
        rec += dur
    return "\n".join(lines)


def _r(seconds: float, fps: Fraction) -> str:
    frames = int(round(seconds * float(fps)))
    f = Fraction(frames) / fps
    return f"{f.numerator}/{f.denominator}s" if f.denominator != 1 else f"{f.numerator}s"


def fcpxml(title: str, source: Path, source_duration: float, clips: list[tuple[float, float, str]], fps: Fraction,
           size: tuple[int, int] = (1920, 1080)) -> str:
    fd = Fraction(1) / fps
    fdur = f"{fd.numerator}/{fd.denominator}s"
    total = sum(b - a for a, b, _ in clips)
    spine, off = [], 0.0
    for a, b, name in clips:
        spine.append(f'          <asset-clip ref="r2" name="{escape(name)}" offset="{_r(off, fps)}" '
                     f'start="{_r(a, fps)}" duration="{_r(b - a, fps)}" tcFormat="NDF"/>')
        off += b - a
    uri = Path(source).resolve().as_uri()
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE fcpxml>
<fcpxml version="1.9">
  <resources>
    <format id="r1" name="FFVideoFormatCustom" frameDuration="{fdur}" width="{size[0]}" height="{size[1]}"/>
    <asset id="r2" name="{escape(Path(source).name)}" start="0s" duration="{_r(source_duration, fps)}" hasVideo="1" hasAudio="1" format="r1">
      <media-rep kind="original-media" src="{escape(uri)}"/>
    </asset>
  </resources>
  <library>
    <event name="ReelCut">
      <project name="{escape(title or 'ReelCut')}">
        <sequence format="r1" duration="{_r(total, fps)}" tcStart="0s" tcFormat="NDF">
          <spine>
{chr(10).join(spine)}
          </spine>
        </sequence>
      </project>
    </event>
  </library>
</fcpxml>
"""


def job_zip(job, job_dir: Path) -> bytes:
    """ZIP with every rendered clip, its subtitles, thumbnail and post texts."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        clips_dir = job_dir / "clips"
        for c in job.clips:
            n = c.index
            for ext in ("mp4", "srt", "jpg"):
                p = clips_dir / f"clip_{n}.{ext}"
                if p.exists():
                    z.write(p, f"clip_{n + 1}.{ext}", compress_type=zipfile.ZIP_STORED if ext == "mp4" else zipfile.ZIP_DEFLATED)
            text = [c.title or "", c.description or "", " ".join(c.hashtags)]
            for k, v in (c.posts or {}).items():
                text += ["", f"--- {k} ---", v]
            z.writestr(f"clip_{n + 1}.txt", "\n".join(text))
        z.writestr("clips.json", json.dumps([c.model_dump() for c in job.clips], ensure_ascii=False, indent=2))
    return buf.getvalue()
