"""LLM-based highlight picking with automatic fallback to the heuristic selector."""
from __future__ import annotations

import logging

from app.services import llm
from app.services.selector import WORD_RE, Clip, select_clips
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


# Clip Type templates: what to ask the LLM for, and offline keywords that boost matching windows.
CLIP_TYPES: dict[str, tuple[str, list[str]]] = {
    "auto": ("", []),
    "viral": ("the most shareable, surprising or emotional moments with a strong hook",
              ["secret", "never", "shocking", "truth", "sabse", "सबसे", "સૌથી", "raaz"]),
    "educational": ("clear teaching moments: a tip, a how-to, an explanation with steps",
                    ["how", "why", "step", "steps", "tip", "learn", "kaise", "kyun", "कैसे", "क्यों", "કેમ", "શીખ"]),
    "funny": ("the funniest moments: jokes, laughter, banter", ["haha", "joke", "funny", "laugh", "mazak", "मज़ाक", "મજાક"]),
    "story": ("a complete short story with a setup and a payoff", ["story", "then", "once", "kahani", "कहानी", "વાર્તા", "phir"]),
    "motivational": ("inspiring, motivational moments", ["dream", "success", "never give", "hard work", "sapna", "सपना", "सफलता", "સપનું"]),
    "podcast": ("a question and its full answer from a podcast or interview", ["?", "question", "sawal", "सवाल", "સવાલ"]),
    "product": ("moments that show or praise a product or offer", ["price", "buy", "offer", "feature", "kharid", "कीमत", "કિંમત"]),
}


def focus_terms(clip_type: str = "auto", prompt: str | None = None) -> list[str]:
    terms = list(CLIP_TYPES.get(clip_type, ("", []))[1])
    if prompt:
        terms += [w for w in WORD_RE.findall(prompt.lower()) if len(w) > 2 and w not in STOP]
    return terms


STOP = {"the", "and", "about", "find", "clips", "clip", "with", "for", "that", "this", "where", "moments", "from"}


def pick_clips(
    transcript: Transcript,
    count: int = 3,
    min_len: float = 20.0,
    max_len: float = 60.0,
    energy: list[float] | None = None,
    clip_type: str = "auto",
    prompt: str | None = None,
    signal: str = "speech",
    visual=None,
) -> tuple[list[Clip], str]:
    """Return (clips, method) where method is ``"llm"`` or ``"heuristic"``."""
    if llm.is_enabled():
        want = CLIP_TYPES.get(clip_type, ("", []))[0]
        focus = (f"Look for {want}.\n" if want else "") + (f"The user asks for: {prompt}\n" if prompt else "")
        ask = (
            focus +
            f"Pick the {count} best clips, each {int(min_len)}-{int(max_len)} seconds, not overlapping.\n"
            'Return {"clips": [{"start": float, "end": float, "score": 1-10, "reason": str}]}\n\n'
            + _transcript_lines(transcript)
        )
        try:
            data = llm.chat_json(SYSTEM, ask)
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
    return select_clips(transcript, count, min_len, max_len, energy, focus_terms(clip_type, prompt), signal,
                         visual), "heuristic"
