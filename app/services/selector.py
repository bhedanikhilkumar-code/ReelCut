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
from app.services.visual import VisualSignals, window_score

HOOK_WORDS = {
    # English
    "secret", "never", "always", "best", "worst", "mistake", "truth", "how", "why",
    "amazing", "shocking", "important", "biggest", "first", "only", "stop",
    # Hindi (Roman + Devanagari)
    "kaise", "kyun", "kyon", "sabse", "galti", "sach", "raaz", "zaroor", "jaruri",
    "kabhi", "dhyan", "कैसे", "क्यों", "सबसे", "गलती", "सच", "राज़", "ज़रूर", "कभी",
    # Gujarati (Roman + script)
    "kem", "sauthi", "bhool", "saachu", "કેમ", "સૌથી", "ભૂલ", "સાચું", "જરૂરી",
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
    focus: list[str] | None = None,
    signal: str = "speech",
    visual: VisualSignals | None = None,
) -> list[Clip]:
    """Return up to ``count`` best non-overlapping clips, sorted by start time.

    ``energy`` (per-second loudness 0..1) adds up to 2 points for lively audio.
    ``focus`` terms (from a prompt or clip type) add up to 18 points, so they outweigh hooks; ``signal`` "energy"
    favours loud, excited moments and "emotion" favours laughter and exclamations; with ``visual`` signals,
    "visual" favours motion and scene changes and "faces" favours time with someone on camera (up to 8 points).
    """
    focus = [f.lower() for f in (focus or []) if f]
    candidates = []
    for s, e, t in _windows(transcript.segments, min_len, max_len):
        score = score_text(t, e - s)
        if energy:
            score += round((6.0 if signal == "energy" else 2.0) * window_energy(energy, s, e), 3)
        if focus:
            score += min(18.0, 6.0 * focus_hits(t, focus))
        if signal == "emotion":
            score += min(12.0, 2.0 * emotion_hits(t))
        if visual is not None:
            score += window_score(visual, s, e, signal)
        candidates.append(Clip(start=s, end=e, score=score, text=t))
    candidates.sort(key=lambda c: c.score, reverse=True)

    chosen: list[Clip] = []
    for c in candidates:
        if all(c.end <= k.start or c.start >= k.end for k in chosen):
            chosen.append(c)
        if len(chosen) == count:
            break
    return sorted(chosen, key=lambda c: c.start)


LAUGH_RE = re.compile(r"\b(?:ha){2,}\b|\[laugh\w*\]|\(laugh\w*\)|हा\s?हा|હા\s?હા|lol|😂", re.I)


def emotion_hits(text: str) -> int:
    """Laughter, exclamations and other signs of strong feeling."""
    return len(LAUGH_RE.findall(text)) * 2 + text.count("!")


def viral_breakdown(text: str, duration: float, energy: float = 0.0) -> dict:
    """Viral score 0-100 with Hook (40 %), Pacing (35 %) and Engagement (25 %) parts."""
    tokens = [t.lower() for t in WORD_RE.findall(text)]
    if not tokens or duration <= 0:
        return {"score": 0, "tier": "Low", "hook": 0, "pacing": 0, "engagement": 0}
    first = tokens[:10]
    hook = 25 + 30 * min(2, sum(t in HOOK_WORDS for t in first)) + (20 if "?" in text[:100] else 0)
    hook += 10 if NUMBER_RE.search(" ".join(first)) else 0
    wps = len(tokens) / duration  # lively speech is about 2.3-3.2 words a second
    pacing = 100 - min(100, abs(wps - 2.7) * 45)
    fillers = sum(t in FILLERS for t in tokens) / len(tokens)
    pacing -= min(30, fillers * 300)
    per_min = 60 / duration
    engagement = 20 + 12 * min(4, (text.count("?") + len(NUMBER_RE.findall(text))) * per_min / 2)
    engagement += 6 * min(3, sum(t in HOOK_WORDS for t in tokens) * per_min / 3) + 4 * min(3, emotion_hits(text))
    engagement += 20 * energy
    parts = {k: int(max(0, min(100, round(v)))) for k, v in (("hook", hook), ("pacing", pacing), ("engagement", engagement))}
    score = round(0.40 * parts["hook"] + 0.35 * parts["pacing"] + 0.25 * parts["engagement"])
    return {"score": score, "tier": "High" if score >= 75 else "Medium" if score >= 50 else "Low", **parts}


def focus_hits(text: str, focus: list[str]) -> int:
    """How many focus terms appear (loose match: 'offers' finds 'offer', '?' counts questions)."""
    tokens = [t.lower() for t in WORD_RE.findall(text)]
    hits = 0
    for f in focus:
        if not f.isalnum() and len(f) <= 2:
            hits += text.count(f)
            continue
        stem = f[:5] if len(f) > 5 else f
        hits += sum(1 for t in tokens if t.startswith(stem) or (len(t) >= 4 and f.startswith(t))) if " " not in f else text.lower().count(f)
    return hits
