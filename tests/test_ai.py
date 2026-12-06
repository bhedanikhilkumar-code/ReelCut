import pytest

from app.core.config import settings
from app.services import ai_picker, llm, metadata
from app.services.transcriber import Segment, Transcript


def transcript():
    segs = [Segment(i * 10.0, (i + 1) * 10.0, f"line {i} sabse badi galti?" if i == 3 else f"line {i}") for i in range(8)]
    return Transcript("hi", 80, segs)


def test_parse_json_tolerates_fences():
    assert llm.parse_json('Sure!\n```json\n{"a": 1}\n```') == {"a": 1}
    with pytest.raises(llm.LLMError):
        llm.parse_json("no json here")


def test_picker_falls_back_when_llm_disabled(monkeypatch):
    monkeypatch.setattr(settings, "llm_base_url", None)
    clips, method = ai_picker.pick_clips(transcript(), count=2, min_len=20, max_len=30)
    assert method == "heuristic" and clips


def test_picker_uses_llm_and_snaps(monkeypatch):
    monkeypatch.setattr(settings, "llm_base_url", "http://fake")
    monkeypatch.setattr(llm, "chat_json", lambda s, u: {"clips": [{"start": 21, "end": 49, "score": 9}]})
    clips, method = ai_picker.pick_clips(transcript(), count=1, min_len=20, max_len=40)
    assert method == "llm"
    assert (clips[0].start, clips[0].end) == (20.0, 50.0)


def test_picker_falls_back_on_llm_error(monkeypatch):
    monkeypatch.setattr(settings, "llm_base_url", "http://fake")

    def boom(s, u):
        raise llm.LLMError("down")

    monkeypatch.setattr(llm, "chat_json", boom)
    _, method = ai_picker.pick_clips(transcript(), count=1, min_len=20, max_len=30)
    assert method == "heuristic"


def test_template_meta(monkeypatch):
    monkeypatch.setattr(settings, "llm_base_url", None)
    m = metadata.generate_meta("Aaj baat karenge. Sabse badi galti kya hai? Paisa bachao paisa.", "hi")
    assert "galti" in m.title
    assert "#shorts" in m.hashtags and "#hindi" in m.hashtags and "#paisa" in m.hashtags
