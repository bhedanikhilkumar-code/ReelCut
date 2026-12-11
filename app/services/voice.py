"""Optional AI voiceover with Piper (offline TTS). Install piper and a voice, then set REELCUT_PIPER_MODEL.

pip install piper-tts   (or put the piper binary on PATH) and download a voice .onnx from
https://huggingface.co/rhasspy/piper-voices (Hindi: hi_IN-*). Without them the feature says what is missing.
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
from pathlib import Path

from app.core.config import settings


class VoiceError(RuntimeError):
    pass


def available() -> bool:
    return bool(shutil.which("piper") and settings.piper_model and Path(settings.piper_model).exists())


def speak(text: str) -> Path:
    if not available():
        raise VoiceError("AI voiceover needs Piper: pip install piper-tts and set REELCUT_PIPER_MODEL to a voice .onnx file")
    out = settings.storage_dir / "voice" / (hashlib.sha1(f"{settings.piper_model}{text}".encode()).hexdigest()[:16] + ".wav")
    out.parent.mkdir(parents=True, exist_ok=True)
    if not out.exists():
        proc = subprocess.run(["piper", "--model", str(settings.piper_model), "--output_file", str(out)],
                              input=text, capture_output=True, text=True)
        if proc.returncode != 0 or not out.exists():
            raise VoiceError(proc.stderr.strip()[:300] or "Piper failed")
    return out
