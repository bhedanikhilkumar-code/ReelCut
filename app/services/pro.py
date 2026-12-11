"""Turn Pro options into a per-clip edit plan and renderer effects (all off by default)."""
from __future__ import annotations

from dataclasses import dataclass, field

import re

from app.services import censor, editing, emoji, fonts, media, renderer, sfx, vocab
from app.services.selector import HOOK_WORDS, NUMBER_RE
from app.services.transcriber import Word


@dataclass
class ClipPlan:
    keep: list[tuple[float, float]]  # clip-relative ranges kept
    words: list[Word]  # caption words on the output timeline
    duration: float
    fx: renderer.Fx = field(default_factory=renderer.Fx)
    warnings: list[str] = field(default_factory=list)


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
    fx.enhance = getattr(opts, "enhance", False)
    if getattr(opts, "transition", "none") == "fade":
        fx.fade = 0.25
    if getattr(opts, "progress_bar", False):
        fx.progress_bar = (opts.brand_color or opts.highlight_color or "FFD400").lstrip("#")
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
    if getattr(opts, "translate_to", None):
        from app.services import translate

        try:
            plan.words = translate.translate_words(plan.words, opts.translate_to)
        except (translate.TranslateError, Exception) as exc:  # noqa: BLE001 - keep the original captions
            plan.warnings.append(f"Captions not translated: {exc}")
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


def brand_fx(opts, plan: ClipPlan) -> None:
    """Logo, your own media overlays and custom emojis onto ``plan.fx.overlays``."""
    logo = media.media_path(getattr(opts, "logo", None))
    if logo is not None:
        plan.fx.overlays.append(renderer.Overlay(logo, 0, 1e9, opts.logo_position, opts.logo_size, 0.9, media.is_video(logo)))
    for ov in getattr(opts, "media_overlays", []):
        path = media.media_path(ov.name)
        if path is not None:
            plan.fx.overlays.append(renderer.Overlay(path, ov.start, ov.end, ov.position, ov.width, 1.0, media.is_video(path)))
    rules = {}
    for entry in getattr(opts, "custom_emojis", []):
        if "=" in entry:
            word, name = (x.strip() for x in entry.split("=", 1))
            path = media.media_path(name)
            if word and path is not None:
                rules[emoji.clean(word)] = path
    if rules:
        spot = {"bottom": "bottom", "middle": "top", "top": "center"}[opts.caption_position]
        last = -1e9
        for w in plan.words:
            path = rules.get(emoji.clean(w.text))
            if path is not None and w.start - last >= 1.5:
                plan.fx.overlays.append(renderer.Overlay(path, w.start, w.start + 1.3, spot, 0.18, 1.0, media.is_video(path)))
                last = w.start


def add_cards(opts, clip_file, size, fontsdir=None) -> None:
    """Put intro / outro cards (text or a library video) around a rendered clip, in place."""
    from app.services import cards

    parts, tmp = [], []
    colour = (opts.brand_color or "#111111").lstrip("#")
    for kind in ("intro", "outro"):
        if kind == "outro":
            parts.append(clip_file)
        vid, text = media.media_path(getattr(opts, f"{kind}_media")), getattr(opts, f"{kind}_text")
        if vid is not None and media.is_video(vid):
            parts.append(vid)
        elif text:
            card = clip_file.with_name(clip_file.stem + f"_{kind}.mp4")
            cards.make_card(text, card, size, colour=colour, fontsdir=fontsdir)
            parts.append(card)
            tmp.append(card)
    if len(parts) == 1:
        return
    joined = clip_file.with_name(clip_file.stem + "_joined.mp4")
    cards.join(parts, joined, size, opts.fps or 30)
    joined.replace(clip_file)
    for t in tmp:
        t.unlink(missing_ok=True)
        t.with_suffix(".ass").unlink(missing_ok=True)
