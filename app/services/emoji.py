"""Auto emoji and keyword highlight for captions (English, Hindi, Gujarati keywords).

Emoji are drawn as colour PNG overlays when Pillow and a colour emoji font are available
(Noto Color Emoji on Linux, Segoe UI Emoji on Windows, Apple Color Emoji on macOS); otherwise they
are written into the captions with the emoji font, which libass draws in one colour.
"""
from __future__ import annotations

import re
import sys
from functools import lru_cache
from pathlib import Path

from app.services.selector import HOOK_WORDS, NUMBER_RE
from app.services.transcriber import Word

EMOJI: dict[str, str] = {}
for emo, words in {
    "💰": "money paisa paise rupees rupee dollar dollars cash income salary profit kamai पैसा पैसे रुपये कमाई પૈસા રૂપિયા કમાણી",
    "🔥": "fire hot viral amazing best crazy aag आग ज़बरदस्त जबरदस्त આગ",
    "💡": "idea tip tips trick hack secret raaz upay आइडिया उपाय राज़ टिप્સ આઇડિયા ઉપાય રહસ્ય",
    "⏰": "time minute minutes hour hours waqt samay jaldi समय वक़्त जल्दी સમય જલ્દી",
    "❤️": "love pyaar pyar dil heart प्यार दिल પ્રેમ દિલ",
    "🚀": "growth grow fast success launch start badhna सफलता शुरू સફળતા શરૂ",
    "😂": "funny laugh joke haha mazak मज़ाक हँसी મજાક હસવું",
    "⚠️": "mistake galti wrong danger warning stop never गलती ख़तरा भूल ભૂલ ખતરો",
    "✅": "right correct yes done sahi haan सही हाँ સાચું હા",
    "🧠": "brain mind think smart dimag दिमाग सोच મગજ વિચાર",
    "📈": "business market sales growth stock invest investment बिज़नेस निवेश ધંધો રોકાણ",
    "🎯": "goal target focus lakshya लक्ष्य ध्यान લક્ષ્ય ધ્યાન",
    "💪": "strong power gym fitness health taakat ताक़त सेहत તાકાત તંદુરસ્તી",
    "📱": "phone mobile app instagram youtube फ़ोन मोबाइल ફોન મોબાઇલ",
}.items():
    for w in words.split():
        EMOJI[w.lower()] = emo

_CLEAN = re.compile(r"[^\w\u0900-\u097F\u0A80-\u0AFF]+")
FONT_PATHS = [
    "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf", "/usr/share/fonts/noto/NotoColorEmoji.ttf",
    "C:/Windows/Fonts/seguiemj.ttf", "/System/Library/Fonts/Apple Color Emoji.ttc",
]
FONT_NAME = "Segoe UI Emoji" if sys.platform == "win32" else "Apple Color Emoji" if sys.platform == "darwin" else "Noto Color Emoji"


def clean(text: str) -> str:
    return _CLEAN.sub("", text.lower())


def pick(words: list[Word], spacing: float = 2.5, limit: int = 8) -> dict[int, str]:
    """Word index -> emoji, at most one every ``spacing`` seconds."""
    out: dict[int, str] = {}
    last = -1e9
    for i, w in enumerate(words):
        emo = EMOJI.get(clean(w.text))
        if emo and w.start - last >= spacing and len(out) < limit:
            out[i] = emo
            last = w.start
    return out


def keywords(words: list[Word]) -> set[str]:
    """Words worth colouring: hook words, numbers and emoji keywords."""
    return {w.text.lower().strip(".,!?।") for w in words
            if clean(w.text) in HOOK_WORDS or clean(w.text) in EMOJI or NUMBER_RE.search(w.text)}


@lru_cache(maxsize=1)
def colour_font() -> str | None:
    try:
        import PIL  # noqa: F401
    except ImportError:
        return None
    return next((f for f in FONT_PATHS if Path(f).exists()), None)


def render_png(emo: str, out: Path) -> Path | None:
    """Draw one emoji as a transparent PNG (None when Pillow or a colour font is missing)."""
    font_path = colour_font()
    if font_path is None:
        return None
    from PIL import Image, ImageDraw, ImageFont

    try:
        font = ImageFont.truetype(font_path, 109)  # CBDT fonts only come in size 109
    except OSError:
        return None
    img = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
    ImageDraw.Draw(img).text((80, 80), emo, font=font, embedded_color=True, anchor="mm")
    bbox = img.getbbox()
    if bbox is None:
        return None
    img.crop(bbox).save(out)
    return out
