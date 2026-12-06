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
