"""Turn Pro options into a per-clip edit plan and renderer effects (all off by default)."""
from __future__ import annotations

from dataclasses import dataclass, field

import re

from app.services import censor, editing, emoji, fonts, renderer, sfx, vocab
from app.services.selector import HOOK_WORDS, NUMBER_RE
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
    words = vocab.fix_words(words, getattr(opts, "vocabulary", None))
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
    total = sum(b - a for a, b in keep)
    if getattr(opts, "auto_zoom", False):
        fx.zoom = zoom_ranges(out_words, total)
    if getattr(opts, "clean_audio", False):
        fx.clean_audio = True
    if getattr(opts, "transition", "none") == "fade":
        fx.fade = 0.25
    if getattr(opts, "progress_bar", False):
        fx.progress_bar = (opts.highlight_color or "FFD400").lstrip("#") if hasattr(opts, "highlight_color") else "FFD400"
    if getattr(opts, "sfx", False):
        joins, acc = [], 0.0
        for a, b in keep[:-1]:
            acc += b - a
            joins.append(acc)
        fx.sfx = [(sfx.sound(name), t) for name, t in sfx.place(joins, [a for a, _ in fx.zoom])]
    return ClipPlan(keep=keep, words=out_words, duration=total, fx=fx)


_EMPH = re.compile(r"[!?]$")


def zoom_ranges(words: list[Word], duration: float, hold: float = 1.6, spacing: float = 3.0) -> list[tuple[float, float]]:
    """Punch in on strong words (hook words, numbers, ! and ?); every ~5 s when none are found."""
    picks: list[float] = []
    for w in words:
        clean = re.sub(r"[^\w\u0900-\u097F\u0A80-\u0AFF]", "", w.text.lower())
        if clean in HOOK_WORDS or NUMBER_RE.search(w.text) or _EMPH.search(w.text):
            if not picks or w.start - picks[-1] >= spacing:
                picks.append(w.start)
    if not picks:
        picks = [t for t in [i * 5.0 + 1.0 for i in range(int(duration // 5))] if t < duration - 1]
    return [(round(t, 3), round(min(t + hold, duration), 3)) for t in picks if t < duration]


def caption_extras(opts, plan: ClipPlan, out_dir, n: int) -> dict:
    """Censor, emoji, keyword colours, fonts and text overlays. Returns extra ``build_ass`` kwargs
    and updates ``plan.words`` / ``plan.fx`` in place."""
    kw: dict = {}
    if getattr(opts, "censor", False):
        plan.words, plan.fx.bleeps = censor.apply(plan.words, opts.censor_words)
    if getattr(opts, "caption_color", None):
        kw["color"] = opts.caption_color
    if getattr(opts, "highlight_color", None):
        kw["highlight"] = opts.highlight_color
    if getattr(opts, "caption_anim", "none") != "none":
        kw["anim"] = opts.caption_anim
    if getattr(opts, "keyword_highlight", False):
        kw["keywords"] = emoji.keywords(plan.words)
    if getattr(opts, "auto_emoji", False):
        picks = emoji.pick(plan.words)
        spot = {"bottom": "bottom", "middle": "top", "top": "center"}[opts.caption_position]
        inline = {}
        for i, emo in picks.items():
            png = emoji.render_png(emo, out_dir / f"clip_{n}_emoji_{i}.png")
            if png is None:
                inline[i] = emo
            else:
                w = plan.words[i]
                plan.fx.overlays.append(renderer.Overlay(png, w.start, w.start + 1.3, spot, 0.16))
        if inline:
            kw["emojis"], kw["emoji_font"] = inline, emoji.FONT_NAME
    font = fonts.font_path(getattr(opts, "caption_font", None))
    if font is not None:
        family = fonts.family_name(font)
        if family:
            kw["font"] = family
            plan.fx.fontsdir = fonts.fonts_dir()
    if getattr(opts, "text_overlays", None):
        kw["overlays"] = [o.model_dump() if hasattr(o, "model_dump") else dict(o) for o in opts.text_overlays]
    return kw
