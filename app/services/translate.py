"""Caption translation: the LLM when configured, else Argos Translate if installed (requirements-extra)."""
from __future__ import annotations

from app.services import llm
from app.services.editing import _sentences
from app.services.transcriber import Word

LANG_NAMES = {
    "en": "English", "hi": "Hindi", "gu": "Gujarati", "mr": "Marathi", "bn": "Bengali", "ta": "Tamil", "te": "Telugu",
    "kn": "Kannada", "ml": "Malayalam", "pa": "Punjabi", "ur": "Urdu", "es": "Spanish", "fr": "French", "de": "German",
    "pt": "Portuguese", "ar": "Arabic", "ru": "Russian", "ja": "Japanese", "ko": "Korean", "zh": "Chinese",
    "id": "Indonesian", "tr": "Turkish", "it": "Italian",
}


class TranslateError(RuntimeError):
    pass


def available() -> str | None:
    """Which engine would translate: "llm", "argos" or None."""
    if llm.is_enabled():
        return "llm"
    try:
        import argostranslate.translate  # noqa: F401
        return "argos"
    except ImportError:
        return None


def translate_lines(lines: list[str], target: str, source: str | None = None) -> list[str]:
    engine = available()
    if engine is None:
        raise TranslateError("Caption translation needs an AI model (REELCUT_LLM_BASE_URL) or "
                             "Argos Translate (pip install -r requirements-extra.txt)")
    if not lines:
        return []
    if engine == "llm":
        numbered = "\n".join(f"{i}: {line}" for i, line in enumerate(lines))
        data = llm.chat_json(
            "You translate video captions naturally and briefly. Reply with JSON only.",
            f"Translate each line into {LANG_NAMES.get(target, target)}. Keep the numbering.\n{numbered}\n\n"
            'Return {"lines": ["...", ...]} with exactly the same number of lines.',
        )
        out = data.get("lines", []) if isinstance(data, dict) else data
        if len(out) != len(lines):
            raise TranslateError("The AI model returned the wrong number of lines")
        return [str(x) for x in out]
    import argostranslate.translate as at

    return [at.translate(line, source or "en", target) for line in lines]


def translate_words(words: list[Word], target: str, source: str | None = None) -> list[Word]:
    """Translate sentence by sentence and spread each translation over that sentence's time."""
    sents = _sentences(words)
    texts = translate_lines([" ".join(w.text for w in s) for s in sents], target, source)
    out: list[Word] = []
    for sent, text in zip(sents, texts):
        parts = text.split() or [""]
        a, b = sent[0].start, sent[-1].end
        step = (b - a) / len(parts)
        out += [Word(round(a + i * step, 3), round(a + (i + 1) * step, 3), p) for i, p in enumerate(parts)]
    return out
