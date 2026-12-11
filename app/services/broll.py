"""B-roll: short cutaways over key moments, from Pexels stock video (your free API key) or AI images
(any OpenAI-compatible images API with your key). Without a key the clip renders without B-roll."""
from __future__ import annotations

import base64
import hashlib
import logging
from pathlib import Path

import httpx

from app.core.config import settings
from app.services import llm
from app.services.metadata import _keywords
from app.services.transcriber import Word

log = logging.getLogger(__name__)


class BrollError(RuntimeError):
    pass


def client() -> httpx.Client:  # replaced in tests
    return httpx.Client(timeout=60, follow_redirects=True)


def cache_dir() -> Path:
    d = settings.storage_dir / "broll"
    d.mkdir(parents=True, exist_ok=True)
    return d


def moments(words: list[Word], duration: float, count: int = 3, hold: float = 2.5) -> list[tuple[float, float, str]]:
    """(start, end, text around it) for up to ``count`` cutaways, at least 6 s apart, never in the first 3 s."""
    out: list[tuple[float, float, str]] = []
    step = max(duration / (count + 1), 6.0)
    t = max(3.0, step)
    while t < duration - 1.5 and len(out) < count:
        near = [w.text for w in words if abs(w.start - t) < 4]
        if near:
            out.append((round(t, 2), round(min(t + hold, duration - 0.5), 2), " ".join(near)))
        t += step
    return out


def search_terms(texts: list[str]) -> list[str]:
    """English stock-search words for each moment (LLM when set up, else the strongest keyword)."""
    if llm.is_enabled() and texts:
        try:
            data = llm.chat_json("You pick stock-footage search terms. Reply with JSON only.",
                                 "For each numbered line give 1-3 English words for a matching stock video.\n"
                                 + "\n".join(f"{i}: {t}" for i, t in enumerate(texts)) + '\n\nReturn {"terms": ["...", ...]}')
            terms = data.get("terms", []) if isinstance(data, dict) else data
            if len(terms) == len(texts):
                return [str(x) for x in terms]
        except (llm.LLMError, AttributeError, TypeError):
            pass
    return [(_keywords(t, 1) or ["city"])[0] for t in texts]


def pexels_video(query: str, portrait: bool = True) -> Path:
    key = settings.pexels_key
    if not key:
        raise BrollError("Stock B-roll needs a free Pexels API key (REELCUT_PEXELS_KEY or the Pro tab)")
    name = cache_dir() / (hashlib.sha1(f"px{query}{portrait}".encode()).hexdigest()[:16] + ".mp4")
    if name.exists():
        return name
    with client() as c:
        res = c.get("https://api.pexels.com/videos/search", headers={"Authorization": key},
                    params={"query": query, "per_page": 3, "orientation": "portrait" if portrait else "landscape", "size": "medium"})
        if res.status_code >= 400:
            raise BrollError(f"Pexels said {res.status_code}")
        vids = res.json().get("videos", [])
        files = [f for v in vids for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and (f.get("height") or 0) >= 720]
        if not files:
            raise BrollError(f"No stock video for '{query}'")
        best = min(files, key=lambda f: f.get("height") or 9999)
        name.write_bytes(c.get(best["link"]).content)
    return name


def ai_image(prompt: str) -> Path:
    base, key = settings.image_base_url or settings.llm_base_url, settings.image_api_key or settings.llm_api_key
    if not base or not key:
        raise BrollError("AI image B-roll needs an images API (REELCUT_IMAGE_BASE_URL and REELCUT_IMAGE_API_KEY)")
    name = cache_dir() / (hashlib.sha1(f"ai{prompt}".encode()).hexdigest()[:16] + ".png")
    if name.exists():
        return name
    with client() as c:
        res = c.post(base.rstrip("/") + "/images/generations", headers={"Authorization": f"Bearer {key}"},
                     json={"model": settings.image_model, "prompt": f"Photo for a short video: {prompt}. No text.",
                           "size": "1024x1536", "n": 1})
        if res.status_code >= 400:
            raise BrollError(f"Images API said {res.status_code}: {res.text[:200]}")
        item = res.json()["data"][0]
        name.write_bytes(base64.b64decode(item["b64_json"]) if item.get("b64_json") else c.get(item["url"]).content)
    return name


def plan(words: list[Word], duration: float, source: str = "pexels", portrait: bool = True) -> tuple[list, list[str]]:
    """Overlays to add and warnings."""
    from app.services.renderer import Overlay

    spots = moments(words, duration)
    terms = search_terms([s[2] for s in spots])
    overlays, warnings = [], []
    for (a, b, _), term in zip(spots, terms):
        try:
            path = ai_image(term) if source == "ai" else pexels_video(term, portrait)
        except (BrollError, httpx.HTTPError) as exc:
            warnings.append(f"B-roll skipped: {exc}")
            break
        overlays.append(Overlay(path, a, b, "center", 1.0, 1.0, source != "ai"))
    return overlays, warnings
