"""LLM-based highlight picking with automatic fallback to the heuristic selector."""
from __future__ import annotations

import logging

from app.services import llm
from app.services.selector import Clip, select_clips
from app.services.transcriber import Transcript

log = logging.getLogger(__name__)

SYSTEM = (
    "You are a short-form video editor for YouTube Shorts and Instagram Reels. "
    "Given a timestamped transcript (it may be Hindi, Gujarati or English), pick the moments "
    "that work on their own: a strong hook in the first seconds, one clear idea, a payoff. "
    "Reply with JSON only."
)


def _transcript_lines(t: Transcript) -> str:
    return "\n".join(f"[{s.start:.1f}-{s.end:.1f}] {s.text}" for s in t.segments)


def _snap(t: Transcript, start: float, end: float) -> tuple[float, float, str]:
    """Snap LLM times to segment boundaries and collect the text."""
    segs = [s for s in t.segments if s.end > start and s.start < end]
    if not segs:
        return start, end, ""
    return segs[0].start, segs[-1].end, " ".join(s.text for s in segs)


def pick_clips(
    transcript: Transcript,
    count: int = 3,
    min_len: float = 20.0,
    max_len: float = 60.0,
    energy: list[float] | None = None,
) -> tuple[list[Clip], str]:
    """Return (clips, method) where method is ``"llm"`` or ``"heuristic"``."""
    if llm.is_enabled():
        prompt = (
            f"Pick the {count} best clips, each {int(min_len)}-{int(max_len)} seconds, not overlapping.\n"
            'Return {"clips": [{"start": float, "end": float, "score": 1-10, "reason": str}]}\n\n'
            + _transcript_lines(transcript)
        )
        try:
            data = llm.chat_json(SYSTEM, prompt)
            raw = data["clips"] if isinstance(data, dict) else data
            clips: list[Clip] = []
            for item in raw:
                s, e, text = _snap(transcript, float(item["start"]), float(item["end"]))
                if not text or not (min_len * 0.75 <= e - s <= max_len * 1.25):
                    continue
                if any(not (e <= c.start or s >= c.end) for c in clips):
                    continue
                clips.append(Clip(start=s, end=e, score=float(item.get("score", 5)), text=text))
            if clips:
                return sorted(clips[:count], key=lambda c: c.start), "llm"
            log.warning("LLM returned no usable clips, falling back to heuristic")
        except (llm.LLMError, KeyError, TypeError, ValueError) as exc:
            log.warning("LLM picker failed (%s), falling back to heuristic", exc)
    return select_clips(transcript, count, min_len, max_len, energy), "heuristic"
