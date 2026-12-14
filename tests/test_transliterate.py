from app.core.models import JobOptions
from app.services.captions import build_ass, romanize_words
from app.services.transcriber import Word
from app.services.transliterate import has_indic, romanize


def test_hindi_reads_like_hinglish():
    assert romanize("आज हम क्या करेंगे") == "aaj ham kya karenge"
    assert romanize("इस एक आदत ने सब बदल दिया") == "is ek aadat ne sab badal diya"


def test_schwa_deletion():
    assert romanize("करना") == "karna"
    assert romanize("समझना") == "samajhna"
    assert romanize("कमल") == "kamal"
    assert romanize("ज़िंदगी") == "zindagi"


def test_short_word_endings():
    assert romanize("नहीं") == "nahin"
    assert romanize("भी") == "bhi"
    assert romanize("भाई") == "bhai"


def test_gujarati():
    assert romanize("કેમ છો") == "kem chho"
    assert romanize("મારું નામ નિખિલ છે") == "maarun naam nikhil chhe"


def test_english_loanwords_come_back():
    assert romanize("यह वीडियो देखो") == "yah video dekho"
    assert romanize("આ વીડિયો જુઓ") == "aa video juo"
    assert romanize("चैनल को सब्सक्राइब करो") == "channel ko subscribe karo"


def test_latin_text_untouched():
    assert romanize("hello भाई, 100%!") == "hello bhai, 100%!"
    assert not has_indic(romanize("मैं ठीक हूँ।"))


def test_words_keep_timing_and_render():
    words = romanize_words([Word(0.0, 0.4, "नमस्ते"), Word(0.4, 0.9, "दोस्तों")])
    assert [w.text for w in words] == ["namaste", "doston"]
    assert words[1].start == 0.4 and words[1].end == 0.9
    assert "namaste" in build_ass(words, style="karaoke")


def test_option_defaults_to_native():
    assert JobOptions().caption_script == "native"
    assert JobOptions(caption_script="roman").caption_script == "roman"


def test_visarga_anusvara_chandrabindu_digits_and_danda():
    from app.services.transliterate import romanize

    assert romanize("दुःख") == "duhkh"
    assert romanize("हंसी") == "hansi"
    assert romanize("मँ") == "man"
    assert romanize("२०२४ में।") == "2024 men."


def test_stray_signs_do_not_crash():
    from app.services.transliterate import has_indic, romanize

    assert romanize("ु") == ""  # a lone vowel sign has nothing to attach to
    assert romanize("abc ं xyz") == "abc  xyz"
    assert has_indic("सच") and not has_indic("plain text")
