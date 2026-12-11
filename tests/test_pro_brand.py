"""Media library, presets, logo, media overlays, custom emojis, intro/outro cards."""
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from app.core.models import JobOptions, MediaOverlay
from app.services import cards, media, pro
from app.services.renderer import has_audio
from app.services.transcriber import Word

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


@pytest.fixture()
def client(tmp_path, monkeypatch):
    from app.core.config import settings
    from app.main import app

    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    return TestClient(app)


def test_media_library_api(client):
    assert client.post("/media", files={"file": ("x.exe", b"1")}).status_code == 422
    assert client.post("/media", files={"file": ("logo.png", b"png")}).status_code == 201
    assert client.get("/media").json() == ["logo.png"]
    assert client.delete("/media/logo.png").status_code == 200 and client.get("/media").json() == []
    assert client.delete("/media/nope.png").status_code == 404


def test_presets_api(client):
    r = client.put("/presets/My brand", json={"caption_style": "beast", "brand_color": "#FF0000", "logo": "logo.png"})
    assert r.status_code == 200 and r.json()["My brand"]["caption_style"] == "beast"
    assert "My brand" in client.get("/presets").json()
    assert client.delete("/presets/My brand").json() == {}
    assert client.put("/presets/x", json={"caption_color": "nope"}).status_code == 422


def test_brand_fx(client):
    (media.media_dir() / "logo.png").write_bytes(b"x")
    (media.media_dir() / "coin.png").write_bytes(b"x")
    words = [Word(0, .5, "money"), Word(1, 1.5, "talk"), Word(3, 3.4, "Money!")]
    opts = JobOptions(logo="logo.png", media_overlays=[MediaOverlay(name="coin.png", start=1, end=2)],
                      custom_emojis=["money=coin.png", "bad=missing.png"])
    plan = pro.plan_clip(opts, words, 0, 4)
    pro.brand_fx(opts, plan)
    ovs = plan.fx.overlays
    assert ovs[0].position == "tr" and ovs[0].end > 100
    assert ovs[1].start == 1 and [o.start for o in ovs[2:]] == [0, 3]
    off = pro.plan_clip(JobOptions(), words, 0, 4)
    pro.brand_fx(JobOptions(), off)
    assert off.fx.overlays == []


@needs_ffmpeg
def test_intro_outro_cards(tmp_path, client):
    clip = tmp_path / "clip_0.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=360x640:rate=25:duration=2",
                    "-f", "lavfi", "-i", "sine=d=2", "-shortest", str(clip)], check=True)
    pro.add_cards(JobOptions(intro_text="भाग 1", outro_text="Follow for more", brand_color="#ff5a1f"), clip, (360, 640))
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(clip)],
                               capture_output=True, text=True).stdout)
    assert 5.0 < dur < 5.5 and has_audio(clip)
    assert not list(tmp_path.glob("*_intro*"))


@needs_ffmpeg
def test_card_without_audio_clip(tmp_path):
    clip = tmp_path / "c.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x320:rate=25:duration=1", str(clip)], check=True)
    card = cards.make_card("Hi", tmp_path / "card.mp4", (320, 320), 1.0)
    out = cards.join([card, clip], tmp_path / "j.mp4", (320, 320))
    assert out.exists()
