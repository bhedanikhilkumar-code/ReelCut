from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_ok():
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["app"] == "ReelCut"
    assert "ffmpeg" in body


def test_web_ui_served():
    res = client.get("/")
    assert res.status_code == 200
    assert "ReelCut" in res.text and "Make Shorts" in res.text


def test_health_reports_tools_and_storage(tmp_path, monkeypatch):
    from app.api import health as h
    from app.core.config import settings

    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    monkeypatch.setattr(settings, "llm_api_key", "sk-should-never-show")
    body = client.get("/health").json()
    assert body["storage_writable"] is True and isinstance(body["ffprobe"], bool)
    assert "sk-should-never-show" not in str(body) and str(tmp_path) not in str(body)

    monkeypatch.setattr(h.shutil, "which", lambda name: None)
    body = client.get("/health").json()
    assert body["status"] == "ok"  # the server is up even when FFmpeg is missing
    assert body["ffmpeg"] is False and body["ready"] is False
    assert any("FFmpeg" in p for p in body["problems"])


def test_health_flags_unwritable_storage(tmp_path, monkeypatch):
    from app.core.config import settings

    blocker = tmp_path / "file"
    blocker.write_text("x")
    monkeypatch.setattr(settings, "storage_dir", blocker / "sub")  # parent is a file
    body = client.get("/health").json()
    assert body["storage_writable"] is False and "storage" in " ".join(body["problems"])
