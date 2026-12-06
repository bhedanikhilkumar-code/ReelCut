"""Pick the most clip-worthy moments from a transcript using text heuristics.

No LLM needed: every candidate window (aligned to segment boundaries) is scored on
hooks (questions, numbers, strong words in English / Hindi / Gujarati), speech
density and filler words, then the best non-overlapping windows are returned.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.services.audio import window_energy
from app.services.transcriber import Segment, Transcript

HOOK_WORDS = {
    # English
    "secret", "never", "always", "best", "worst", "mistake", "truth", "how", "why",
    "amazing", "shocking", "important", "biggest", "first", "only", "stop",
    # Hindi (Roman + Devanagari)
    "kaise", "kyun", "kyon", "sabse", "galti", "sach", "raaz", "zaroor", "jaruri",
    "kabhi", "dhyan", "कैसे", "क्यों", "सबसे", "गलती", "सच", "राज़", "ज़रूर", "कभी",
    # Gujarati (Roman + script)
    "kem", "sauthi", "bhool", "saachu", "jaruri", "કેમ", "સૌથી", "ભૂલ", "સાચું", "જરૂરી",
}
FILLERS = {"um", "uh", "like", "matlab", "toh", "haan", "acha", "achha", "basically", "actually"}
NUMBER_RE = re.compile(r"\d+|[०-९]+|[૦-૯]+")
WORD_RE = re.compile(r"[\w\u0900-\u097F\u0A80-\u0AFF]+", re.UNICODE)


@dataclass
class Clip:
    start: float
    end: float
    score: float
    text: str

    @property
    def duration(self) -> float:
        return self.end - self.start


def score_text(text: str, duration: float) -> float:
    tokens = [t.lower() for t in WORD_RE.findall(text)]
    if not tokens or duration <= 0:
        return 0.0
    hooks = sum(1 for t in tokens if t in HOOK_WORDS)
    fillers = sum(1 for t in tokens if t in FILLERS)
    numbers = len(NUMBER_RE.findall(text))
    questions = text.count("?") + text.count("？")
    density = len(tokens) / duration  # words per second, ~2-3 is lively speech

    score = 2.0 * hooks + 1.5 * questions + 1.0 * numbers
    score += min(density, 3.5)
    score -= 1.0 * fillers
    # bonus if the clip opens strong (hook in first 8 words)
    if any(t in HOOK_WORDS for t in tokens[:8]) or "?" in text[:80]:
        score += 2.0
    return round(score, 3)


def _windows(segments: list[Segment], min_len: float, max_len: float):
    for i in range(len(segments)):
        text_parts: list[str] = []
        for j in range(i, len(segments)):
            text_parts.append(segments[j].text)
            length = segments[j].end - segments[i].start
            if length > max_len:
                break
            if length >= min_len:
                yield segments[i].start, segments[j].end, " ".join(text_parts)


def select_clips(
    transcript: Transcript,
    count: int = 3,
    min_len: float = 20.0,
    max_len: float = 60.0,
    energy: list[float] | None = None,
) -> list[Clip]:
    """Return up to ``count`` best non-overlapping clips, sorted by start time.

    ``energy`` (per-second loudness 0..1) adds up to 2 points for lively audio.
    """
    candidates = []
    for s, e, t in _windows(transcript.segments, min_len, max_len):
        score = score_text(t, e - s)
        if energy:
            score += round(2.0 * window_energy(energy, s, e), 3)
        candidates.append(Clip(start=s, end=e, score=score, text=t))
    candidates.sort(key=lambda c: c.score, reverse=True)

    chosen: list[Clip] = []
    for c in candidates:
        if all(c.end <= k.start or c.start >= k.end for k in chosen):
            chosen.append(c)
        if len(chosen) == count:
            break
    return sorted(chosen, key=lambda c: c.start)
