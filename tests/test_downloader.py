import pytest

from app.services.downloader import DownloadError, download_video, is_youtube_url


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://youtu.be/dQw4w9WgXcQ",
        "https://youtube.com/shorts/abcdef123",
        "m.youtube.com/watch?v=dQw4w9WgXcQ",
    ],
)
def test_valid_youtube_urls(url):
    assert is_youtube_url(url)


@pytest.mark.parametrize("url", ["https://vimeo.com/123", "hello", ""])
def test_invalid_urls(url):
    assert not is_youtube_url(url)


def test_download_rejects_invalid_url(tmp_path):
    with pytest.raises(DownloadError):
        download_video("https://example.com/video", tmp_path)
