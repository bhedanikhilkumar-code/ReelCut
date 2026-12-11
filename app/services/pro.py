"""Turn Pro options into a per-clip edit plan and renderer effects (all off by default)."""
from __future__ import annotations

from dataclasses import dataclass, field

from app.services import editing, renderer
from app.services.transcriber import Word


@dataclass
class ClipPlan:
    keep: list[tuple[float, float]]  # clip-relative ranges kept
    words: list[Word]  # caption words on the output timeline
    duration: float
    fx: renderer.Fx = field(default_factory=renderer.Fx)


def plan_clip(opts, words: list[Word], start: float, end: float, manual_cuts=()) -> ClipPlan:
    """``words`` are clip-relative; ``manual_cuts`` are absolute source times (text-based trimming)."""
    duration = end - start
    cuts: list[tuple[float, float]] = [(a - start, b - start) for a, b in manual_cuts]
    if getattr(opts, "remove_silence", False):
        cuts += editing.silence_cuts(words, duration, opts.silence_gap)
    if getattr(opts, "remove_fillers", False):
        cuts += editing.filler_cuts(words)
    if getattr(opts, "remove_bad_takes", False):
        cuts += editing.bad_take_cuts(words)
    keep = editing.keep_ranges(duration, cuts) if cuts else [(0.0, duration)]
    out_words = editing.remap_words(words, keep) if cuts else words
    fx = renderer.Fx(resolution=opts.resolution, fps=opts.fps)
    if cuts:
        fx.keep = [(start + a, start + b) for a, b in keep]
    return ClipPlan(keep=keep, words=out_words, duration=sum(b - a for a, b in keep), fx=fx)
