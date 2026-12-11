"""Custom vocabulary: hint names/brands to Whisper and fix words it keeps getting wrong.

Each entry is either a plain term ("ReelCut", "Atmiya") used as a Whisper hint, or a
"wrong=right" pair ("reel cut=ReelCut") applied as a case-insensitive find and replace.
"""
from __future__ import annotations

import re

from app.services.transcriber import Transcript, Word


def split(entries: list[str] | None) -> tuple[list[str], list[tuple[str, str]]]:
    terms, pairs = [], []
    for e in entries or []:
        if "=" in e:
            a, b = (x.strip() for x in e.split("=", 1))
            if a:
                pairs.append((a, b))
                if b:
                    terms.append(b)
        elif e.strip():
            terms.append(e.strip())
    return terms, pairs


def prompt(entries: list[str] | None) -> str | None:
    terms, _ = split(entries)
    return ", ".join(dict.fromkeys(terms)) or None


def fix_text(text: str, pairs: list[tuple[str, str]]) -> str:
    for a, b in pairs:
        text = re.sub(rf"(?<!\w){re.escape(a)}(?!\w)", b, text, flags=re.I)
    return text


def fix_words(words: list[Word], entries: list[str] | None) -> list[Word]:
    """Single-word replacements on caption words (multi-word fixes apply to segment text)."""
    _, pairs = split(entries)
    if not pairs:
        return words
    return [Word(w.start, w.end, fix_text(w.text, pairs)) for w in words]


def fix_transcript(t: Transcript, entries: list[str] | None) -> Transcript:
    _, pairs = split(entries)
    if not pairs:
        return t
    for seg in t.segments:
        seg.text = fix_text(seg.text, pairs)
        seg.words = fix_words(seg.words, entries)
    return t
