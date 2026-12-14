"""Downloader, LLM client, background loop and the LLM paths of metadata / edit / translate, all offline."""
import httpx
import pytest

from app.core.config import settings
from app.services import downloader, llm


class FakeYDL:
    calls: list = []
    info: dict = {}
    error: Exception | None = None

    def __init__(self, opts):
        FakeYDL.calls.append(opts)
        self.opts = opts

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def extract_info(self, url, download):
        if FakeYDL.error:
            raise FakeYDL.error
        if download:
            from pathlib import Path

            Path(self.opts["outtmpl"].replace("%(ext)s", "mp4")).write_bytes(b"video")
        return FakeYDL.info


@pytest.fixture
def ydl(monkeypatch):
    FakeYDL.calls, FakeYDL.info, FakeYDL.error = [], {}, None
    monkeypatch.setattr(downloader.yt_dlp, "YoutubeDL", FakeYDL)
    return FakeYDL


def test_download_video_sets_timeouts_and_returns_metadata(ydl, tmp_path):
    ydl.info = {"title": "Talk", "duration": 61.5, "id": "abc"}
    res = downloader.download_video("https://youtu.be/abcdefgh", tmp_path / "job")
    assert res.path.name == "source.mp4" and res.title == "Talk" and res.duration == 61.5 and res.video_id == "abc"
    opts = ydl.calls[0]
    assert opts["socket_timeout"] == settings.download_socket_timeout and opts["noplaylist"] is True


def test_download_video_errors(ydl, tmp_path):
    with pytest.raises(downloader.DownloadError, match="Not a web link"):
        downloader.download_video("file:///etc/passwd", tmp_path)
    ydl.error = downloader.yt_dlp.utils.DownloadError("Video unavailable")
    with pytest.raises(downloader.DownloadError, match="Video unavailable"):
        downloader.download_video("https://youtu.be/abcdefgh", tmp_path)


def test_download_without_output_file(ydl, tmp_path, monkeypatch):
    def no_file(self, url, download):
        return {"title": "x"}

    monkeypatch.setattr(FakeYDL, "extract_info", no_file)
    with pytest.raises(downloader.DownloadError, match="source.mp4 was not created"):
        downloader.download_video("https://youtu.be/abcdefgh", tmp_path)


def test_list_playlist(ydl):
    ydl.info = {"entries": [{"id": "a1", "title": "One"}, {"id": "b2", "title": "[Private video]"}, {"id": "c3", "title": "Three"}]}
    vids = downloader.list_playlist("https://www.youtube.com/playlist?list=PL1234567890ab", 5)
    assert [v["title"] for v in vids] == ["One", "Three"]
    with pytest.raises(downloader.DownloadError):
        downloader.list_playlist("https://youtu.be/abcdefgh")


# ---- LLM client ----

class FakeResponse:
    def __init__(self, status=200, body=None):
        self.status_code, self._body = status, body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("bad", request=httpx.Request("POST", "http://llm"), response=httpx.Response(self.status_code))

    def json(self):
        return self._body


@pytest.fixture
def llm_on(monkeypatch):
    monkeypatch.setattr(settings, "llm_base_url", "http://llm.test/v1/")
    monkeypatch.setattr(settings, "llm_api_key", "sk-test")
    sent = {}

    def install(reply=None, status=200, exc=None):
        def post(url, json, headers, timeout):
            sent.update(url=url, json=json, headers=headers, timeout=timeout)
            if exc:
                raise exc
            return FakeResponse(status, {"choices": [{"message": {"content": reply}}]})

        monkeypatch.setattr(llm.httpx, "post", post)
        return sent

    return install


def test_chat_json_sends_key_and_parses_fenced_json(llm_on):
    sent = llm_on('Sure!\n```json\n{"title": "Hi"}\n```')
    assert llm.chat_json("sys", "user") == {"title": "Hi"}
    assert sent["url"] == "http://llm.test/v1/chat/completions"
    assert sent["headers"]["Authorization"] == "Bearer sk-test" and sent["timeout"] == settings.llm_timeout


def test_chat_json_errors(llm_on, monkeypatch):
    llm_on("x", status=500)
    with pytest.raises(llm.LLMError, match="LLM request failed"):
        llm.chat_json("s", "u")
    llm_on(exc=httpx.ConnectError("refused"))
    with pytest.raises(llm.LLMError):
        llm.chat_json("s", "u")
    llm_on("no json here")
    with pytest.raises(llm.LLMError, match="No JSON"):
        llm.chat_json("s", "u")
    llm_on("{bad json}")
    with pytest.raises(llm.LLMError, match="Bad JSON"):
        llm.chat_json("s", "u")
    monkeypatch.setattr(settings, "llm_base_url", None)
    with pytest.raises(llm.LLMError, match="not configured"):
        llm.chat_json("s", "u")


def test_metadata_uses_llm_and_falls_back(llm_on):
    from app.services import metadata

    llm_on('{"title": "AI title", "description": "d", "hashtags": ["shorts", "#ai"]}')
    meta = metadata.generate_meta("Sabse badi galti kya hai?", "hi")
    assert meta.title == "AI title" and meta.hashtags == ["#shorts", "#ai"]
    llm_on('{"oops": 1}')  # missing keys -> template
    assert metadata.generate_meta("Sabse badi galti kya hai?", "hi").title.startswith("Sabse")
    llm_on('{"youtube": "YT post", "x": "' + "w " * 200 + '"}')
    posts = metadata.platform_posts("T", "D", ["#a"], "text", "en")
    assert posts["youtube"] == "YT post" and len(posts["x"]) <= 280 and posts["tiktok"]


def test_chat_edit_llm_paths(llm_on):
    from app.services import chat_edit

    current = {"aspect": "9:16", "font_size": 78, "remove_silence": False}
    llm_on('{"changes": {"aspect": "1:1", "not_an_option": 1}}')
    assert chat_edit.parse("make it square", current) == {"aspect": "1:1"}
    llm_on('{"changes": {}}')  # nothing useful -> offline rules
    assert chat_edit.parse("remove silences", current).get("remove_silence") is True
    llm_on('{"ideas": [{"title": "Idea", "hook": "h", "script": ["a"]}]}')
    assert chat_edit.ideas(["C1"], "some text", "en") == [{"title": "Idea", "hook": "h", "script": ["a"]}]
    llm_on(status=500)
    ideas = chat_edit.ideas([], "pricing pricing strategy strategy customers", "en")
    assert len(ideas) == 5 and all(i["title"] and i["script"] for i in ideas)


def test_translate_with_llm(llm_on):
    from app.services import translate
    from app.services.transcriber import Word

    llm_on('{"lines": ["Hello friends"]}')
    assert translate.available() == "llm"
    assert translate.translate_lines(["Namaste dosto"], "en") == ["Hello friends"]
    assert translate.translate_lines([], "en") == []
    words = [Word(0.0, 0.5, "Namaste"), Word(0.5, 1.0, "dosto.")]
    out = translate.translate_words(words, "en")
    assert [w.text for w in out] == ["Hello", "friends"] and out[0].start == 0.0 and out[-1].end == 1.0
    llm_on('{"lines": ["a", "b"]}')
    with pytest.raises(translate.TranslateError, match="wrong number"):
        translate.translate_lines(["one"], "en")


def test_translate_without_any_engine(monkeypatch):
    import builtins

    from app.services import translate

    monkeypatch.setattr(settings, "llm_base_url", None)
    real_import = builtins.__import__

    def no_argos(name, *a, **k):
        if name.startswith("argostranslate"):
            raise ImportError(name)
        return real_import(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", no_argos)
    assert translate.available() is None
    with pytest.raises(translate.TranslateError, match="needs an AI model"):
        translate.translate_lines(["x"], "en")


# ---- background loop ----

def test_background_tick_survives_failures(monkeypatch, caplog):
    from app.services import background, scheduler, watcher

    ran = []

    def boom():
        raise RuntimeError("disk full")

    monkeypatch.setattr(scheduler, "run_due", boom)
    monkeypatch.setattr(watcher, "run_due", lambda start: ran.append(start))
    background.tick()
    assert ran == [background._start_job]
    assert "Background task failed" in caplog.text


def test_background_start_is_once_only(monkeypatch):
    from app.services import background

    started = []

    class FakeThread:
        def __init__(self, target, name=None, daemon=None, args=()):
            started.append(name)

        def start(self):
            pass

    monkeypatch.setattr(background, "_started", False)
    monkeypatch.setattr(background.threading, "Thread", FakeThread)
    background.start()
    background.start()
    assert started == ["reelcut-background"]
    background._start_job(object())  # hands the job to a thread
    assert len(started) == 2
