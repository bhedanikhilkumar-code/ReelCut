"""Audio helpers: extract mono WAV and compute per-second loudness."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from app.services import proc

SAMPLE_RATE = 16_000


def extract_wav(video: Path, out: Path) -> Path:
    """Extract 16 kHz mono WAV (what Whisper wants)."""
    proc.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-vn", "-ac", "1",
         "-ar", str(SAMPLE_RATE), "-c:a", "pcm_s16le", str(out)],
        check=True,
    )
    return out


def loudness_per_second(wav: Path) -> list[float]:
    """RMS energy for each second, normalised to 0..1."""
    raw = np.frombuffer(wav.read_bytes()[44:], dtype=np.int16).astype(np.float32)
    if raw.size == 0:
        return []
    seconds = raw.size // SAMPLE_RATE
    if seconds == 0:
        return [1.0]
    frames = raw[: seconds * SAMPLE_RATE].reshape(seconds, SAMPLE_RATE)
    rms = np.sqrt(np.mean(frames**2, axis=1))
    peak = float(rms.max()) or 1.0
    return [round(float(v) / peak, 4) for v in rms]


def window_energy(energy: list[float], start: float, end: float) -> float:
    """Mean loudness (0..1) between ``start`` and ``end`` seconds."""
    a, b = int(start), max(int(end), int(start) + 1)
    chunk = energy[a:b]
    return float(sum(chunk) / len(chunk)) if chunk else 0.0
