"""Pro C19: Reddit post -> captioned reel over your own background video."""
import json
import shutil
import subprocess

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core import store
from app.core.config import settings
from app.core.models import JobOptions, JobStatus
from app.services import reddit

POST = [{"data": {"children": [{"data": {
    "title": "TIFU by **locking** myself out", "subreddit": "tifu", "author": "someone",
    "selftext": "So this happened [today](https://x.y). I went out.\n\n> quoted line\n\n- a list item\n\nEdit: thanks all!\n\nTL;DR: keys inside.",
}}]}}, {"data": {"children": []}}]

HAS_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    calls = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        return httpx.Response(200, json=POST)

    monkeypatch.setattr(reddit, "client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    return calls


@pytest.mark.parametrize("url", [
    "https://www.reddit.com/r/tifu/comments/abc123/tifu_by_locking/",
    "https://old.reddit.com/r/tifu/comments/abc123/x/?utm_source=share",
    "https://reddit.com/r/tifu/comments/abc123",
])
def test_json_url_normalises_hosts(url):
    assert reddit.json_url(url) == "https://www.reddit.com/r/tifu/comments/abc123/.json"


@pytest.mark.parametrize("url", ["", "https://example.com/r/x/comments/abc", "https://www.reddit.com/r/tifu/",
                                 "javascript:alert(1)", "https://www.reddit.com.evil.com/r/a/comments/abc12"])
def test_json_url_rejects_other_links(url):
    with pytest.raises(reddit.RedditError):
        reddit.json_url(url)


def test_fetch_and_script(env):
    post = reddit.fetch_post("https://www.reddit.com/r/tifu/comments/abc123/x/")
    assert env[0].url.params["raw_json"] == "1" and "ReelCut" in env[0].headers["user-agent"]
    assert (post.title, post.subreddit) == ("TIFU by **locking** myself out", "tifu")
    script = reddit.make_script(post)
    assert script.startswith("TIFU by locking myself out. So this happened today.")
    assert "http" not in script and "Edit" not in script and "*" not in script and ">" not in script
    assert "In short: keys inside." in script


def test_script_cuts_at_sentence():
    body = " ".join(["This is sentence number %d of many." % i for i in range(60)])
    s = reddit.make_script(reddit.RedditPost("Title", body, "s", "a", "u"), max_words=50)
    assert len(s.split()) <= 50 and s.endswith(".")
    with pytest.raises(reddit.RedditError, match="no text"):
        reddit.make_script(reddit.RedditPost("", "", "s", "a", "u"))


@pytest.mark.parametrize("status,msg", [(404, "did not show"), (403, "did not show"), (429, "rate-limiting"), (500, "said 500")])
def test_fetch_errors(monkeypatch, status, msg):
    monkeypatch.setattr(reddit, "client", lambda: httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(status))))
    with pytest.raises(reddit.RedditError, match=msg):
        reddit.fetch_post("https://www.reddit.com/r/a/comments/abc12/")


def test_fetch_not_a_post(monkeypatch):
    monkeypatch.setattr(reddit, "client", lambda: httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={}))))
    with pytest.raises(reddit.RedditError, match="did not return"):
        reddit.fetch_post("https://www.reddit.com/r/a/comments/abc12/")


def test_timed_words_fill_duration_in_order():
    words = reddit.timed_words("One two. Three four five!", 10.0)
    assert [w.text for w in words] == ["One", "two.", "Three", "four", "five!"]
    assert words[0].start == pytest.approx(0.15) and words[-1].end == pytest.approx(9.8, abs=0.01)
    assert all(a.end <= b.start + 1e-6 for a, b in zip(words, words[1:]))
    assert reddit.timed_words("", 5) == []
    assert reddit.reading_seconds("a b c") == 4.0 and reddit.reading_seconds(" ".join(["w"] * 26)) == 10.0


def test_command_captions_only_has_silent_track(tmp_path):
    cmd = reddit.build_command(tmp_path / "bg.mp4", tmp_path / "o.mp4", tmp_path / "s.ass", 12.5, None)
    assert "anullsrc=r=44100:cl=stereo" in cmd and cmd[cmd.index("-t") + 1] == "12.50"
    assert cmd[cmd.index("-stream_loop") + 1] == "-1"
    assert "crop=1080:1920" in cmd[cmd.index("-filter_complex") + 1]
    with_voice = reddit.build_command(tmp_path / "bg.mp4", tmp_path / "o.mp4", None, 5, tmp_path / "v.wav")
    assert str(tmp_path / "v.wav") in with_voice and "subtitles" not in " ".join(with_voice)


def test_api_validates_link_and_background(env):
    from app.main import create_app

    client = TestClient(create_app())
    assert client.post("/reddit/reel", json={"url": "https://x.com/a", "background": "bg.mp4"}).status_code == 422
    res = client.post("/reddit/reel", json={"url": "https://www.reddit.com/r/a/comments/abc12/", "background": "nope.mp4"})
    assert res.status_code == 422 and "background" in res.json()["detail"]


def test_api_starts_job(env, monkeypatch):
    from app.main import create_app
    from app.services import media

    (media.media_dir() / "bg.mp4").write_bytes(b"0")
    seen = {}
    monkeypatch.setattr(reddit, "run_job", lambda job, url, bg, voice, words, style: seen.update(
        url=url, bg=bg.name, voice=voice, words=words, style=style))
    client = TestClient(create_app())
    res = client.post("/reddit/reel", json={"url": "https://www.reddit.com/r/a/comments/abc12/", "background": "bg.mp4"})
    assert res.status_code == 202 and res.json()["source"].startswith("reddit:")
    assert seen == {"url": "https://www.reddit.com/r/a/comments/abc12/", "bg": "bg.mp4", "voice": False,
                    "words": 170, "style": "karaoke"}


def test_run_job_failure_is_reported(env, monkeypatch, tmp_path):
    monkeypatch.setattr(reddit, "client", lambda: httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(404))))
    job = store.create("reddit:x", JobOptions())
    out = reddit.run_job(job, "https://www.reddit.com/r/a/comments/abc12/", tmp_path / "bg.mp4")
    assert out.status == JobStatus.failed and "did not show" in out.error


def test_run_job_voice_missing_falls_back_to_captions(env, monkeypatch, tmp_path):
    from app.services import voice

    monkeypatch.setattr(voice, "available", lambda: False)
    monkeypatch.setattr(reddit, "render", lambda script, title, bg, out, v, style: 9.5)
    job = store.create("reddit:x", JobOptions())
    out = reddit.run_job(job, "https://www.reddit.com/r/tifu/comments/abc123/", tmp_path / "bg.mp4", use_voice=True)
    assert out.status == JobStatus.done and "captions only" in out.message
    clip = out.clips[0]
    assert clip.end == 9.5 and clip.hashtags == ["#reddit", "#tifu"] and clip.video_url.endswith("/clips/0/video")
    assert out.title.startswith("r/tifu: ")


@pytest.mark.skipif(not HAS_FFMPEG, reason="needs ffmpeg")
def test_render_real_ffmpeg(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    bg = tmp_path / "bg.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=25:duration=2",
                    "-pix_fmt", "yuv420p", str(bg)], check=True)
    out = tmp_path / "reel.mp4"
    script = "Short story here. It ends now."
    dur = reddit.render(script, "Title", bg, out, None, "boxed")
    assert dur == 4.0 and out.with_suffix(".srt").exists()
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration",
                                      "-of", "json", str(out)], capture_output=True, text=True, check=True).stdout)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    assert (v["width"], v["height"]) == (1080, 1920)
    assert any(s["codec_type"] == "audio" for s in info["streams"])
    assert float(info["format"]["duration"]) == pytest.approx(4.0, abs=0.3)  # background looped past its 2 s
