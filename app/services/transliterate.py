"""Turn Hindi (Devanagari) and Gujarati script into casual Roman text.

Creators who speak Hinglish or Gujarati-English mix usually caption in Roman
letters the way people type on WhatsApp ("aaj hum kya karenge"), not in a
scholarly scheme ("āja hama kyā kareṅge"). This module does that offline with
no extra dependencies:

* one consonant/vowel table shared by both scripts (Gujarati is mapped onto
  Devanagari first, the Unicode blocks are parallel);
* the usual Hindi schwa-deletion rule, so करना becomes "karna", not "karana";
* a small list of English words that speech-to-text writes in Indian script
  (वीडियो, ફોન), which are given back their English spelling.
"""
from __future__ import annotations

import re
import unicodedata

_GU_START, _GU_END, _GU_SHIFT = 0x0A81, 0x0AFF, 0x0A80 - 0x0900

_VOWELS = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo", "ऋ": "ri",
    "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऑ": "o", "ऍ": "e",
}
_MATRAS = {
    "ा": "aa", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo", "ृ": "ri",
    "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ॉ": "o", "ॅ": "e",
}
_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "ळ": "l", "व": "v",
    "श": "sh", "ष": "sh", "स": "s", "ह": "h",
}
_NUKTA_FORMS = {"क": "q", "ख": "kh", "ग": "g", "ज": "z", "ड": "d", "ढ": "dh", "फ": "f", "य": "y"}
_VIRAMA, _NUKTA, _ANUSVARA, _CHANDRA, _VISARGA = "्", "़", "ं", "ँ", "ः"
_DIGITS = {chr(0x0966 + i): str(i) for i in range(10)}
_PUNCT = {"।": ".", "॥": "."}

# English words that speech-to-text spells in Indian script. Keys are
# Devanagari; Gujarati spellings are mapped to Devanagari before lookup.
LOANWORDS = {
    "वीडियो": "video", "विडियो": "video", "वीडियोज": "videos", "फोन": "phone", "फ़ोन": "phone",
    "मोबाइल": "mobile", "चैनल": "channel", "सब्सक्राइब": "subscribe", "लाइक": "like",
    "कमेंट": "comment", "शेयर": "share", "बिजनेस": "business", "बिज़नेस": "business",
    "मार्केटिंग": "marketing", "इंटरनेट": "internet", "ऑनलाइन": "online", "ओनलाइन": "online",
    "सोशल": "social", "मीडिया": "media", "इंस्टाग्राम": "Instagram", "यूट्यूब": "YouTube",
    "कंपनी": "company", "स्टार्टअप": "startup", "प्रोडक्ट": "product", "कस्टमर": "customer",
    "टाइम": "time", "ओके": "ok", "थैंक": "thank", "थैंक्स": "thanks", "सर": "sir",
    "कॉलेज": "college", "कोलेज": "college", "स्कूल": "school", "जॉब": "job", "जोब": "job",
    "आइडिया": "idea", "प्लान": "plan", "गेम": "game", "टीम": "team", "फ्री": "free",
    "मनी": "money", "लाइफ": "life", "लाइव": "live", "पॉडकास्ट": "podcast", "शॉर्ट्स": "shorts",
    "रील": "reel", "रील्स": "reels", "एआई": "AI", "ऐप": "app", "एप": "app", "डेटा": "data",
    "सॉफ्टवेयर": "software", "हेलो": "hello", "हैलो": "hello", "बाय": "bye", "सॉरी": "sorry",
    "प्लीज": "please", "प्लीज़": "please", "बेस्ट": "best", "टिप्स": "tips", "ट्रिक": "trick",
}

_INDIC = re.compile(r"[\u0900-\u097F\u0A80-\u0AFF]+")


def _to_devanagari(text: str) -> str:
    out = []
    for ch in text:
        cp = ord(ch)
        out.append(chr(cp - _GU_SHIFT) if _GU_START <= cp <= _GU_END else ch)
    # NFD splits precomposed nukta letters (U+0958..U+095F) into base + nukta.
    return unicodedata.normalize("NFD", "".join(out))


def _syllables(word: str) -> list[list]:
    """Split a Devanagari word into [onset, vowel, coda, has_schwa] units."""
    units: list[list] = []
    i = 0
    while i < len(word):
        ch = word[i]
        if ch in _CONSONANTS:
            roman = _CONSONANTS[ch]
            if i + 1 < len(word) and word[i + 1] == _NUKTA:
                roman = _NUKTA_FORMS.get(ch, roman)
                i += 1
            nxt = word[i + 1] if i + 1 < len(word) else ""
            if nxt == _VIRAMA:
                units.append([roman, "", "", False])
                i += 2
                continue
            if nxt in _MATRAS:
                units.append([roman, _MATRAS[nxt], "", False])
                i += 2
                continue
            units.append([roman, "a", "", True])
        elif ch in _VOWELS:
            units.append(["", _VOWELS[ch], "", False])
        elif ch in (_ANUSVARA, _CHANDRA) and units:
            units[-1][2] += "n"
        elif ch == _VISARGA and units:
            units[-1][2] += "h"
        elif ch in _MATRAS and units:  # stray matra
            units[-1][1] = _MATRAS[ch]
        elif ch in _DIGITS:
            units.append([_DIGITS[ch], "", "", False])
        elif ch in _PUNCT:
            units.append([_PUNCT[ch], "", "", False])
        i += 1
    return units


def _delete_schwas(units: list[list]) -> None:
    """Hindi drops the inherent 'a' at the end of a word and in V C_C V spots."""
    def vowel_kept(u):
        return bool(u[1])

    if len(units) > 1 and units[-1][3] and not units[-1][2]:
        units[-1][1] = ""
    for i in range(len(units) - 2, 0, -1):
        u, prev, nxt = units[i], units[i - 1], units[i + 1]
        if (u[3] and not u[2] and vowel_kept(prev) and not prev[2] and vowel_kept(nxt)
                and nxt[0]):
            u[1] = ""


def _romanize_word(word: str) -> str:
    if word in LOANWORDS:
        return LOANWORDS[word]
    units = _syllables(word)
    _delete_schwas(units)
    out = []
    for n, (onset, vowel, coda, _schwa) in enumerate(units):
        last = n == len(units) - 1
        nxt = units[n + 1] if not last else None
        if last or (nxt and not nxt[0]):
            # Long vowels at the end of a word, or before another vowel, are
            # typed short: nahi, bhi, karie, bhai.
            vowel = {"ee": "i", "oo": "u"}.get(vowel, vowel)
            if vowel == "aa" and (n > 0 or not last):
                vowel = "a"
        elif vowel == "aa" and n > 0 and not coda and nxt and nxt[1]:
            vowel = "a"  # open syllable inside the word: kamana, gujarati
        if coda.startswith("n") and nxt and nxt[0][:1] in ("p", "b", "m"):
            coda = "m" + coda[1:]
        out.append(onset + vowel + coda)
    return "".join(out)


def romanize(text: str) -> str:
    """Return ``text`` with every Hindi or Gujarati run written in casual Roman letters."""
    return _INDIC.sub(lambda m: _romanize_word(_to_devanagari(m.group(0))), text)


def has_indic(text: str) -> bool:
    return bool(_INDIC.search(text))
