"""Speech-to-text with faster-whisper, keeping word-level timestamps."""
from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from pathlib import Path

# Every language Whisper knows (99) plus "auto".
WHISPER_LANGUAGES = (
    "en zh de es ru ko fr ja pt tr pl ca nl ar sv it id hi fi vi he uk el ms cs ro da hu ta no th ur hr bg lt la mi ml "
    "cy sk te fa lv bn sr az sl kn et mk br eu is hy ne mn bs kk sq sw gl mr pa si km sn yo so af oc ka be tg sd gu am "
    "yi lo uz fo ht ps tk nn mt sa lb my bo tl mg as tt haw ln ha ba jw su yue"
).split()
SUPPORTED_LANGUAGES = set(WHISPER_LANGUAGES) | {"auto"}


@dataclass
class Word:
    start: float
    end: float
    text: str


@dataclass
class Segment:
    start: float
    end: float
    text: str
    words: list[Word] = field(default_factory=list)


@dataclass
class Transcript:
    language: str
    duration: float
    segments: list[Segment]

    def to_json(self, path: Path) -> None:
        path.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")

    @classmethod
    def from_json(cls, path: Path) -> Transcript:
        data = json.loads(path.read_text(encoding="utf-8"))
        segments = [
            Segment(
                start=s["start"],
                end=s["end"],
                text=s["text"],
                words=[Word(**w) for w in s.get("words", [])],
            )
            for s in data["segments"]
        ]
        return cls(language=data["language"], duration=data["duration"], segments=segments)


class ModelError(RuntimeError):
    """The Whisper speech model could not be loaded."""


_model_lock = threading.Lock()


def _load_model(model_size: str):
    """The Whisper model for ``model_size``, loaded once and shared by every job (thread-safe)."""
    with _model_lock:  # two jobs starting together must not load (and download) the model twice
        return _cached_model(model_size)


@lru_cache(maxsize=2)
def _cached_model(model_size: str):
    try:
        from faster_whisper import WhisperModel  # heavy import, load lazily
    except ImportError as exc:  # pragma: no cover - faster-whisper is a hard requirement
        raise ModelError("faster-whisper is not installed: pip install -r requirements.txt") from exc
    try:
        return WhisperModel(model_size, device="auto", compute_type="int8")
    except Exception as exc:  # noqa: BLE001 - download, disk and CPU errors all land here
        raise ModelError(
            f"Could not load the Whisper speech model '{model_size}'. The first run downloads it, so check your "
            f"internet connection and free disk space, then try again. ({exc})"
        ) from exc


def transcribe(audio_path: Path, language: str = "auto", model_size: str = "small",
               initial_prompt: str | None = None) -> Transcript:
    """Transcribe ``audio_path`` and return segments with word timestamps.

    ``language`` is ``hi`` (Hindi), ``gu`` (Gujarati), ``en`` or ``auto``.
    """
    if language not in SUPPORTED_LANGUAGES:
        raise ValueError(f"Unsupported language '{language}', use one of {sorted(SUPPORTED_LANGUAGES)}")

    model = _load_model(model_size)
    raw_segments, info = model.transcribe(
        str(audio_path),
        language=None if language == "auto" else language,
        word_timestamps=True,
        vad_filter=True,
        **({"initial_prompt": initial_prompt} if initial_prompt else {}),
    )

    segments: list[Segment] = []
    for seg in raw_segments:
        words = [
            Word(start=round(w.start, 3), end=round(w.end, 3), text=w.word.strip())
            for w in (seg.words or [])
            if w.word.strip()
        ]
        segments.append(Segment(start=round(seg.start, 3), end=round(seg.end, 3), text=seg.text.strip(), words=words))

    return Transcript(language=info.language, duration=float(info.duration), segments=segments)
