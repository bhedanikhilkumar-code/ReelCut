from types import SimpleNamespace

import pytest

from app.services import transcriber
from app.services.transcriber import Transcript, transcribe


class FakeModel:
    def transcribe(self, path, language, word_timestamps, vad_filter):
        words = [
            SimpleNamespace(start=0.0, end=0.4, word=" Namaste"),
            SimpleNamespace(start=0.4, end=0.9, word=" dosto"),
        ]
        segs = [SimpleNamespace(start=0.0, end=0.9, text=" Namaste dosto", words=words)]
        return iter(segs), SimpleNamespace(language=language or "hi", duration=0.9)


@pytest.fixture(autouse=True)
def fake_model(monkeypatch):
    monkeypatch.setattr(transcriber, "_load_model", lambda size: FakeModel())


def test_transcribe_returns_word_timestamps(tmp_path):
    t = transcribe(tmp_path / "a.wav", language="hi")
    assert t.language == "hi"
    assert t.segments[0].text == "Namaste dosto"
    assert [w.text for w in t.segments[0].words] == ["Namaste", "dosto"]


def test_transcript_json_roundtrip(tmp_path):
    t = transcribe(tmp_path / "a.wav", language="gu")
    out = tmp_path / "transcript.json"
    t.to_json(out)
    assert Transcript.from_json(out) == t


def test_rejects_unknown_language(tmp_path):
    with pytest.raises(ValueError):
        transcribe(tmp_path / "a.wav", language="xx")
