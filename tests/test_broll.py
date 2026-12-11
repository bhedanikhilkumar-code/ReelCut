"""Pexels and AI image B-roll with mocked APIs; no key = clear warning."""
import base64

import httpx
import pytest

from app.core.config import settings
from app.services import broll, llm
from app.services.transcriber import Word

WORDS = [Word(i, i + .5, w) for i, w in enumerate("money is the secret of business growth and success in life today friends".split())]


def handler(req):
    u = str(req.url)
    if "pexels.com/videos/search" in u:
        assert req.headers["Authorization"] == "PX" and req.url.params["orientation"] == "portrait"
        return httpx.Response(200, json={"videos": [{"video_files": [
            {"file_type": "video/mp4", "height": 1920, "link": "https://cdn/big.mp4"},
            {"file_type": "video/mp4", "height": 1280, "link": "https://cdn/hd.mp4"}]}]})
    if u.startswith("https://cdn/"):
        return httpx.Response(200, content=b"mp4:" + u.encode())
    if "images/generations" in u:
        return httpx.Response(200, json={"data": [{"b64_json": base64.b64encode(b"png").decode()}]})
    return httpx.Response(404)


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    monkeypatch.setattr(llm, "is_enabled", lambda: False)
    monkeypatch.setattr(broll, "client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))


def test_moments_spacing():
    m = broll.moments(WORDS, 14)
    assert m and all(a >= 3 for a, _, _ in m) and all(b - a <= 2.5 for a, b, _ in m)
    assert all(m[i + 1][0] - m[i][0] >= 6 for i in range(len(m) - 1))


def test_no_key_warns(monkeypatch):
    monkeypatch.setattr(settings, "pexels_key", None)
    ovs, warn = broll.plan(WORDS, 14)
    assert ovs == [] and "Pexels API key" in warn[0]


def test_pexels_picks_smallest_hd_and_caches(monkeypatch):
    monkeypatch.setattr(settings, "pexels_key", "PX")
    ovs, warn = broll.plan(WORDS, 14)
    assert ovs and not warn and ovs[0].video and ovs[0].path.read_bytes() == b"mp4:https://cdn/hd.mp4"
    assert broll.pexels_video("money") == broll.pexels_video("money")


def test_ai_images(monkeypatch):
    monkeypatch.setattr(settings, "image_base_url", "https://img.example/v1")
    monkeypatch.setattr(settings, "image_api_key", "k")
    ovs, warn = broll.plan(WORDS, 14, source="ai")
    assert ovs and ovs[0].path.read_bytes() == b"png" and not ovs[0].video
