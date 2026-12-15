"""Title, description and hashtags for each clip (LLM when available, else template)."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import asdict, dataclass

from app.services import llm
from app.services.selector import HOOK_WORDS, WORD_RE

STOPWORDS = {
    "the", "and", "is", "a", "to", "of", "in", "it", "that", "this", "you", "for", "on", "with",
    "hai", "hain", "ka", "ki", "ke", "ko", "se", "me", "mein", "aur", "toh", "ye", "yeh", "wo",
    "kya", "na", "bhi", "ek", "par", "ho", "tha", "thi", "છે", "અને", "તો", "એ", "ના", "ની", "નો",
    "है", "और", "का", "की", "के", "को", "से", "में", "यह", "वो", "भी",
}
BASE_TAGS = ["#shorts", "#reels", "#viral"]
LANG_TAGS = {"hi": "#hindi", "gu": "#gujarati", "en": "#english"}


@dataclass
class ClipMeta:
    title: str
    description: str
    hashtags: list[str]

    def as_dict(self) -> dict:
        return asdict(self)


def _keywords(text: str, n: int = 4) -> list[str]:
    words = [w.lower() for w in WORD_RE.findall(text) if len(w) > 2 and not w.isdigit()]
    counts = Counter(w for w in words if w not in STOPWORDS)
    return [w for w, _ in counts.most_common(n)]


def template_meta(text: str, language: str = "hi") -> ClipMeta:
    sentences = re.split(r"(?<=[.!?।])\s+", text.strip())
    hook = next((s for s in sentences if "?" in s or any(h in s.lower().split() for h in HOOK_WORDS)), sentences[0])
    title = hook.strip()
    if len(title) > 70:
        title = title[:67].rsplit(" ", 1)[0] + "..."
    tags = BASE_TAGS + ([LANG_TAGS[language]] if language in LANG_TAGS else [])
    tags += ["#" + k for k in _keywords(text)]
    description = text.strip()[:200] + ("..." if len(text.strip()) > 200 else "")
    return ClipMeta(title=title, description=description, hashtags=list(dict.fromkeys(tags)))


def generate_meta(text: str, language: str = "hi") -> ClipMeta:
    if llm.is_enabled():
        try:
            data = llm.chat_json(
                "You write catchy, honest YouTube Shorts metadata. Reply with JSON only.",
                f"Language: {language}. Clip transcript:\n{text}\n\n"
                'Return {"title": "<=70 chars, in the clip\'s language", "description": "1-2 lines", '
                '"hashtags": ["#shorts", ...6-10 tags]}',
            )
            if not isinstance(data, dict):
                raise TypeError("expected a JSON object")
            tags = [t if t.startswith("#") else "#" + t for t in data["hashtags"]]
            return ClipMeta(title=str(data["title"])[:100], description=str(data["description"]), hashtags=tags)
        except (llm.LLMError, KeyError, TypeError):
            pass
    return template_meta(text, language)


PLATFORMS = ("youtube", "instagram", "tiktok", "linkedin", "x")


def _cut(text: str, n: int) -> str:
    return text if len(text) <= n else text[: n - 1].rsplit(" ", 1)[0] + "…"


def template_posts(title: str, description: str, hashtags: list[str]) -> dict[str, str]:
    tags = [t for t in hashtags if t.lower() not in ("#shorts", "#reels")]
    return {
        "youtube": f"{title}\n\n{description}\n\n{' '.join(['#shorts'] + tags[:4])}",
        "instagram": f"{title}\n\n{description}\n.\n{' '.join(['#reels'] + tags[:9])}",
        "tiktok": _cut(f"{title} {' '.join(['#fyp'] + tags[:4])}", 150),
        "linkedin": f"{title}\n\n{description}\n\nWhat do you think?\n\n{' '.join(tags[:3])}",
        "x": _cut(f"{title} {' '.join(tags[:2])}", 280),
    }


def platform_posts(title: str, description: str, hashtags: list[str], text: str, language: str = "hi") -> dict[str, str]:
    """A ready-to-paste post for each platform (LLM rewrite when available, else templates)."""
    base = template_posts(title, description, hashtags)
    if llm.is_enabled():
        try:
            data = llm.chat_json(
                "You write social posts for short videos, honest and in the clip's language. Reply with JSON only.",
                f"Language: {language}. Title: {title}\nClip transcript:\n{text[:2000]}\n\n"
                'Return {"youtube": "...", "instagram": "...", "tiktok": "<=150 chars", "linkedin": "...", "x": "<=280 chars"}. '
                "Include fitting hashtags.",
            )
            for k in PLATFORMS:
                if isinstance(data, dict) and str(data.get(k, "")).strip():
                    base[k] = _cut(str(data[k]).strip(), 280) if k == "x" else str(data[k]).strip()
        except (llm.LLMError, TypeError):
            pass
    return base
