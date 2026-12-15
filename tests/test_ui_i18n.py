"""Every UI text and accessible label exists in English, Hindi and Gujarati, and key a11y hooks are in place."""
import re
from pathlib import Path

HTML = (Path(__file__).resolve().parents[1] / "app" / "static" / "index.html").read_text(encoding="utf-8")
STR = r'"(?:[^"\\]|\\.)*"'
ENTRY = re.compile(rf"\b([A-Za-z_]\w*): \[\s*({STR}),\s*({STR}),\s*({STR})\s*\]")


def ui_keys() -> dict[str, tuple[str, str, str]]:
    block = HTML[HTML.index("const UI = {"): HTML.index("const t = (k")]  # UI plus the Object.assign extensions
    return {m.group(1): (m.group(2), m.group(3), m.group(4)) for m in ENTRY.finditer(block)}


def test_every_ui_entry_has_three_non_empty_languages():
    keys = ui_keys()
    assert len(keys) > 300
    empty = [k for k, v in keys.items() if any(x == '""' for x in v)]
    assert not empty, empty


def test_every_referenced_key_is_translated():
    keys = ui_keys()
    used = set(re.findall(r'data-i18n(?:-ph|-aria)?="([\w]+)"', HTML))
    used |= set(re.findall(r'\bt\("([A-Za-z_]\w*)"\s*[,)]', HTML))  # literal keys, not "g_" + id
    missing = sorted(k for k in used if k not in keys)
    assert not missing, missing


def test_new_phase2_labels_exist_in_all_languages():
    keys = ui_keys()
    for k in ("ytMore", "rdT", "rdBg", "rdVoice", "rdVoiceS", "rdGo", "rdS", "rdNoBg", "sgVisual", "sgFaces",
              "a_skip", "a_close", "a_use"):
        en, hi, gu = keys[k]
        assert en != hi and en != gu, k  # really translated, not copied


def test_accessibility_hooks():
    assert '<a class="skip" href="#main"' in HTML and '<main id="main" tabindex="-1">' in HTML
    assert 'aria-hidden="true" inert>' in HTML  # the closed accounts drawer is not reachable by Tab
    assert "el.inert = on" in HTML and "[role=tablist]" in HTML and "ArrowRight" in HTML
    assert ".ob.sel:focus-within" in HTML  # the top-bar selects hide their own outline
    # Static aria-labels are translated through data-i18n-aria.
    assert not re.findall(r'aria-label="[A-Z][a-z]+(?: [a-z]+)*"(?! data-i18n-aria)', HTML.split("<script")[0])
