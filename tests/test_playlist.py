import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.services import downloader


def test_playlist_url_detection():
    assert downloader.is_playlist_url("https://www.youtube.com/playlist?list=PLabcdefghij123")
    assert downloader.playlist_id("https://youtube.com/watch?v=abc123xyz&list=PLabcdefghij123") == "PLabcdefghij123"
    assert not downloader.is_playlist_url("https://youtu.be/abc123xyz")


def test_entries_skip_private_and_limit():
    entries = [{"id": "a1"}, {"id": "b2", "title": "[Private video]"}, {"id": "c3", "title": "C"}, {"id": "d4"}]
    vids = downloader.entries_to_videos(entries, limit=2)
    assert [v["url"][-2:] for v in vids] == ["a1", "c3"]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    monkeypatch.setattr("app.pipeline.run", lambda job: job)
    from app.main import create_app

    return TestClient(create_app())


def test_playlist_endpoint_creates_jobs(client, monkeypatch):
    monkeypatch.setattr(downloader, "list_playlist", lambda url, limit: [
        {"url": "https://www.youtube.com/watch?v=aaaaaaa", "title": "One"},
        {"url": "https://www.youtube.com/watch?v=bbbbbbb", "title": "Two"},
    ])
    res = client.post("/jobs/playlist", json={"url": "https://www.youtube.com/playlist?list=PLabcdefghij123", "clips": 2})
    assert res.status_code == 202
    data = res.json()
    assert data["playlist_id"] == "PLabcdefghij123"
    assert [j["title"] for j in data["jobs"]] == ["One", "Two"]
    assert data["jobs"][0]["options"]["clips"] == 2


def test_playlist_endpoint_rejects_video_link(client):
    assert client.post("/jobs/playlist", json={"url": "https://youtu.be/abcdefg"}).status_code == 422
