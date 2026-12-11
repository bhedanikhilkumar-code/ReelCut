"""Auto-censor curse words: mask them in captions and bleep them in the audio."""
from __future__ import annotations

import re

from app.services.transcriber import Word

# Common English, Hindi and Gujarati swear words (Roman and native script). Users can add their own.
DEFAULT_WORDS = {
    "fuck", "fucking", "fucked", "fucker", "motherfucker", "shit", "bullshit", "bitch", "bastard", "asshole",
    "dick", "cunt", "whore", "slut", "damn", "crap", "piss",
    "chutiya", "chutiye", "chutia", "madarchod", "behenchod", "bhenchod", "bc", "mc", "bsdk", "bhosdike",
    "gandu", "gaand", "lund", "lauda", "lavda", "randi", "harami", "haramkhor", "kamina", "kutta", "kutti",
    "saala", "saali", "bakchod", "jhaant", "tatti",
    "चूतिया", "मादरचोद", "बहनचोद", "भोसड़ीके", "गांडू", "गांड", "लंड", "लौड़ा", "रंडी", "हरामी", "कमीना", "कुत्ता", "साला", "बकचोद",
    "ગાંડુ", "ભોસડીના", "હરામી", "કમીનો", "કૂતરો", "ચૂતિયા", "લવડા", "રાંડ",
}
_CLEAN = re.compile(r"[^\w\u0900-\u097F\u0A80-\u0AFF]+")


def word_list(extra: list[str] | None = None) -> set[str]:
    return DEFAULT_WORDS | {e.strip().lower() for e in (extra or []) if e.strip()}


def is_bad(text: str, words: set[str]) -> bool:
    return _CLEAN.sub("", text.lower()) in words


def mask(text: str) -> str:
    """'fucking' -> 'f******' (keeps punctuation)."""
    m = re.search(r"[\w\u0900-\u097F\u0A80-\u0AFF]+", text)
    if not m:
        return text
    core = m.group(0)
    return text[: m.start()] + core[0] + "*" * (len(core) - 1) + text[m.end():]


def apply(words: list[Word], extra: list[str] | None = None) -> tuple[list[Word], list[tuple[float, float]]]:
    """Masked copy of ``words`` and the time ranges to bleep."""
    bad = word_list(extra)
    out, bleeps = [], []
    for w in words:
        if is_bad(w.text, bad):
            out.append(Word(w.start, w.end, mask(w.text)))
            bleeps.append((w.start, w.end))
        else:
            out.append(w)
    return out, bleeps
