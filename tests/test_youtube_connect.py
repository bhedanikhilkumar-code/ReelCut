import json

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.services import publisher

CLIENT = {"installed": {"client_id": "id.apps.googleusercontent.com", "client_secret": "s",
                        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                        "token_uri": "https://oauth2.googleapis.com/token", "redirect_uris": ["http://localhost"]}}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    publisher._pending.clear()
    from app.main import create_app

    return TestClient(create_app())


def test_status_starts_disconnected(client):
    assert client.get("/youtube/status").json() == {"connected": False, "has_client": False, "accounts": []}


def test_rejects_wrong_file(client):
    assert client.post("/youtube/client", files={"file": ("x.json", b"{}")}).status_code == 422
    assert client.post("/youtube/client", files={"file": ("x.json", b"nope")}).status_code == 422


def test_connect_needs_client(client):
    assert client.get("/youtube/connect", follow_redirects=False).status_code == 409


def test_connect_redirects_to_google_with_loopback_callback(client):
    assert client.post("/youtube/client", files={"file": ("c.json", json.dumps(CLIENT).encode())}).status_code == 201
    res = client.get("/youtube/connect", follow_redirects=False)
    assert res.status_code in (302, 307)
    loc = res.headers["location"]
    assert loc.startswith("https://accounts.google.com/")
    assert "redirect_uri=http%3A%2F%2F127.0.0.1" in loc and "youtube.upload" in loc
    assert len(publisher._pending) == 1


def test_callback_saves_token(client):
    class FakeCreds:
        def to_json(self):
            return '{"token": "t"}'

    class FakeFlow:
        credentials = FakeCreds()

        def fetch_token(self, code):
            assert code == "abc"

    publisher._pending["st"] = (FakeFlow(), "main")
    res = client.get("/youtube/callback?state=st&code=abc", follow_redirects=False)
    assert res.headers["location"] == "/?youtube=connected"
    assert client.get("/youtube/status").json()["connected"] is True
    assert client.post("/youtube/disconnect").json()["connected"] is False


def test_callback_unknown_state(client):
    assert client.get("/youtube/callback?state=zzz&code=abc").status_code == 400
