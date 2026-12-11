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
        download_video("not a link", tmp_path)


@pytest.mark.parametrize("url", ["https://www.twitch.tv/videos/123", "https://kick.com/x/videos/1", "https://www.loom.com/share/ab",
                                 "https://rumble.com/v1-x.html", "https://www.dailymotion.com/video/x8", "https://cdn.site/a.mp4"])
def test_other_sites_are_accepted(url):
    from app.services.downloader import is_supported_url

    assert is_supported_url(url) and not is_supported_url("ftp://x/y") and not is_supported_url("file:///etc/passwd")
