"""Jump-cut editing on word timestamps: silence, filler words, bad takes and text-based cuts.

Everything works in clip-relative seconds (0 = clip start) and returns *cuts* (ranges to drop).
``keep_ranges`` turns cuts into the ranges the renderer keeps; ``remap_words`` moves caption
words onto the shortened timeline.
"""
from __future__ import annotations

import logging
import re

from app.services import llm
from app.services.transcriber import Word

log = logging.getLogger(__name__)

# Only sounds that are never real words in English, Hindi or Gujarati speech.
FILLER_WORDS = {
    "um", "umm", "ummm", "uh", "uhh", "uhm", "erm", "er", "ah", "ahh", "hmm", "hm", "mm", "mmm",
    "अं", "उम्म", "हम्म", "अम्म", "ઉમ્મ", "હમ્મ", "અં",
}
_NORM = re.compile(r"[^\w\u0900-\u097F\u0A80-\u0AFF]+")

Cut = tuple[float, float]


def norm(text: str) -> str:
    return _NORM.sub("", text.lower())


def silence_cuts(words: list[Word], duration: float, gap: float = 0.6, pad: float = 0.12) -> list[Cut]:
    """Pauses longer than ``gap`` between words (and before the first / after the last word)."""
    cuts: list[Cut] = []
    edges = [(0.0, 0.0)] + [(w.start, w.end) for w in words] + [(duration, duration)]
    for (_, prev_end), (nxt_start, _) in zip(edges, edges[1:]):
        if nxt_start - prev_end > gap:
            a, b = prev_end + (pad if prev_end > 0 else 0), nxt_start - (pad if nxt_start < duration else 0)
            if b - a > 0.05:
                cuts.append((round(a, 3), round(b, 3)))
    return cuts


def filler_cuts(words: list[Word]) -> list[Cut]:
    return [(w.start, w.end) for w in words if norm(w.text) in FILLER_WORDS]


def _sentences(words: list[Word], pause: float = 0.5) -> list[list[Word]]:
    out: list[list[Word]] = []
    for w in words:
        if not out or w.start - out[-1][-1].end > pause or out[-1][-1].text.rstrip().endswith((".", "?", "!", "।")):
            out.append([])
        out[-1].append(w)
    return out


def restart_cuts(words: list[Word]) -> list[Cut]:
    """Offline bad-take finder: a phrase that is restarted (same first words) keeps only the last try,
    and stutters like "I I think" drop the repeated word."""
    cuts: list[Cut] = []
    sents = _sentences(words)
    for cur, nxt in zip(sents, sents[1:]):
        head = [norm(w.text) for w in cur[:3]]
        if len(head) >= 2 and head == [norm(w.text) for w in nxt[: len(head)]]:
            cuts.append((cur[0].start, nxt[0].start))
    for a, b in zip(words, words[1:]):
        if norm(a.text) and norm(a.text) == norm(b.text) and b.start - a.end < 0.4:
            cuts.append((a.start, b.start))
    return cuts


def bad_take_cuts(words: list[Word]) -> list[Cut]:
    """Bad takes via the LLM when configured, else the offline restart detector."""
    if llm.is_enabled() and words:
        sents = _sentences(words)
        lines = "\n".join(f"{i}: {' '.join(w.text for w in s)}" for i, s in enumerate(sents))
        try:
            data = llm.chat_json(
                "You are a video editor removing bad takes: false starts, repeated attempts, abandoned sentences. "
                "Reply with JSON only.",
                f'Numbered lines of a clip:\n{lines}\n\nReturn {{"drop": [line numbers to remove]}}. Keep the last good attempt.',
            )
            drop = data.get("drop", []) if isinstance(data, dict) else data
            return [(sents[i][0].start, sents[i][-1].end) for i in drop if isinstance(i, int) and 0 <= i < len(sents)]
        except (llm.LLMError, AttributeError, TypeError) as exc:
            log.warning("LLM bad-take pass failed (%s); using the offline detector", exc)
    return restart_cuts(words)


def merge(cuts: list[Cut]) -> list[Cut]:
    out: list[list[float]] = []
    for a, b in sorted((min(a, b), max(a, b)) for a, b in cuts):
        if out and a <= out[-1][1] + 0.02:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


def keep_ranges(duration: float, cuts: list[Cut], min_piece: float = 0.08) -> list[Cut]:
    """Ranges of [0, duration] left after removing ``cuts``."""
    keep, t = [], 0.0
    for a, b in merge(cuts):
        a, b = max(a, 0.0), min(b, duration)
        if a - t >= min_piece:
            keep.append((round(t, 3), round(a, 3)))
        t = max(t, b)
    if duration - t >= min_piece:
        keep.append((round(t, 3), round(duration, 3)))
    return keep or [(0.0, duration)]


def remap_time(t: float, keep: list[Cut]) -> float | None:
    """Clip time -> time on the cut timeline (None if ``t`` was cut)."""
    acc = 0.0
    for a, b in keep:
        if a <= t <= b:
            return round(acc + t - a, 3)
        acc += b - a
    return None


def remap_words(words: list[Word], keep: list[Cut]) -> list[Word]:
    """Words that sit fully inside one kept range, moved onto the cut timeline."""
    out, offsets, acc = [], [], 0.0
    for a, b in keep:
        offsets.append(acc)
        acc += b - a
    for w in words:
        for (a, b), off in zip(keep, offsets):
            if a - 0.01 <= w.start and w.end <= b + 0.01 and w.end > a + 0.01:
                s = max(w.start, a)
                out.append(Word(start=round(off + s - a, 3), end=round(off + min(w.end, b) - a, 3), text=w.text))
                break
    return out
