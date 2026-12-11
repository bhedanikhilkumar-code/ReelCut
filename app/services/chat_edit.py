"""Edit by asking: turn "remove the silences and make it square" into option changes, then re-render.

Uses the LLM when set up; the offline parser understands common English and Hinglish phrases.
"""
from __future__ import annotations

import re

from app.services import llm

STYLES = ("karaoke", "boxed", "minimal", "hormozi", "beast", "pop", "neon", "single")
# phrase pattern -> (option, value when asked for)
RULES: list[tuple[str, str, object]] = [
    (r"silen|pause|chup", "remove_silence", True),
    (r"filler|\bum+\b|\buh+\b", "remove_fillers", True),
    (r"bad take|retake|restart|repeat", "remove_bad_takes", True),
    (r"zoom", "auto_zoom", True),
    (r"emoji", "auto_emoji", True),
    (r"highlight|key ?word", "keyword_highlight", True),
    (r"censor|curse|swear|gaali|gali|bleep", "censor", True),
    (r"clean|noise|denois|awaaz saaf|audio saaf", "clean_audio", True),
    (r"sound effect|sfx|whoosh", "sfx", True),
    (r"progress", "progress_bar", True),
    (r"b-?roll|stock footage|cutaway", "broll", True),
    (r"thumbnail", "thumbnail", True),
    (r"hook|headline", "hook_title", True),
    (r"hinglish|roman", "caption_script", "roman"),
    (r"\b16[:x/]9\b|landscape|horizontal", "aspect", "16:9"),
    (r"\b1[:x/]1\b|square", "aspect", "1:1"),
    (r"\b4[:x/]5\b", "aspect", "4:5"),
    (r"\b9[:x/]16\b|vertical|portrait", "aspect", "9:16"),
    (r"\b4k\b|2160", "resolution", 2160),
    (r"\b2k\b|1440", "resolution", 1440),
    (r"60 ?fps", "fps", 60),
    (r"\bfade", "transition", "fade"),
    (r"split", "layout", "split"),
    (r"follow|track", "layout", "track"),
]
NEG = re.compile(r"\b(no|not|without|don'?t|remove the|turn off|disable|stop|band|mat|nahi|nahin|hatao)\b")
POS_ONLY = {"remove_silence", "remove_fillers", "remove_bad_takes"}  # "remove the silences" means turn ON


def parse_offline(text: str, current: dict) -> dict:
    low = text.lower()
    changes: dict = {}
    for clause in re.split(r",|\band\b|\baur\b|;|\.", low):
        for pat, key, val in RULES:
            if not re.search(pat, clause):
                continue
            negated = bool(NEG.search(clause)) and not (key in POS_ONLY and re.search(r"remove|cut|hatao|kaat", clause))
            if isinstance(val, bool):
                changes[key] = not negated
            elif not negated:
                changes[key] = val
    for s in STYLES:
        if re.search(rf"\b{s}\b", low):
            changes["caption_style"] = s
    if re.search(r"no captions|captions off|without captions|caption hatao", low):
        changes["caption_style"] = "none"
    for pos in ("top", "middle", "bottom"):
        if re.search(rf"caption\w* (?:at |on |to )?(?:the )?{pos}|{pos} caption", low):
            changes["caption_position"] = pos
    size = int(current.get("font_size", 78))
    if re.search(r"bigger|larger|badi|bada", low):
        changes["font_size"] = min(140, size + 14)
    elif re.search(r"smaller|chhot", low):
        changes["font_size"] = max(30, size - 14)
    m = re.search(r"translate (?:\w+ )?(?:to|into) (\w+)", low)
    if m:
        from app.services.translate import LANG_NAMES

        code = next((c for c, n in LANG_NAMES.items() if n.lower() == m.group(1)), None)
        if code:
            changes["translate_to"] = code
    return changes


def parse(text: str, current: dict) -> dict:
    """Option changes for an instruction; only known option names come back."""
    if llm.is_enabled():
        try:
            data = llm.chat_json(
                "You turn video-editing requests into option changes for ReelCut. Reply with JSON only.",
                f"Current options: {current}\nRequest: {text}\n"
                "Return {\"changes\": {option: new value}} using only option names that exist above.",
            )
            ch = data.get("changes", {}) if isinstance(data, dict) else {}
            ch = {k: v for k, v in ch.items() if k in current}
            if ch:
                return ch
        except (llm.LLMError, AttributeError, TypeError):
            pass
    return parse_offline(text, current)


def ideas(titles: list[str], text: str, language: str = "en") -> list[dict]:
    """Follow-up video ideas with a one-line hook and a short script outline."""
    if llm.is_enabled():
        try:
            data = llm.chat_json(
                "You suggest short-video ideas for a creator, in their language. Reply with JSON only.",
                f"Language: {language}. Their clips: {titles}\nTranscript excerpt:\n{text[:3000]}\n\n"
                'Return {"ideas": [{"title": "...", "hook": "...", "script": ["beat 1", "beat 2", "beat 3"]}]} with 5 ideas.',
            )
            out = data.get("ideas", []) if isinstance(data, dict) else []
            if out:
                return out[:8]
        except (llm.LLMError, AttributeError, TypeError):
            pass
    from app.services.metadata import _keywords

    kws = _keywords(text, 4) or ["this topic"]
    main = kws[0]
    return [
        {"title": f"Part 2: {titles[0]}" if titles else f"More about {main}", "hook": "You asked for part 2, so here it is.",
         "script": ["Recap the last clip in one line", "Give the next step", "Ask what they want next"]},
        {"title": f"3 mistakes people make with {main}", "hook": f"Stop doing this with {main}.",
         "script": ["Mistake 1 and why it hurts", "Mistake 2 with an example", "Mistake 3 and the fix"]},
        {"title": f"{main.title()} explained in 30 seconds", "hook": f"{main.title()} in plain words.",
         "script": ["One-line definition", "Everyday example", "One action to take today"]},
        {"title": f"My honest take on {kws[1] if len(kws) > 1 else main}", "hook": "Unpopular opinion:",
         "script": ["State the opinion", "Two reasons", "Invite replies"]},
        {"title": f"Q&A: your questions about {main}", "hook": "You asked, I answer.",
         "script": ["Read a real comment", "Answer in 3 points", "Next question teaser"]},
    ]
