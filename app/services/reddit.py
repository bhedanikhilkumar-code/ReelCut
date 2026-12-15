"""Reddit post -> short reel (Pro C19): read a public post, write a short script, put it as captions over
your own background video, optionally read aloud with Piper.

Only the public ``.json`` view of one post is read (no account, no API key). Nothing runs unless you ask for it.
Without Piper and a voice the reel is captions-only with a silent audio track, so platforms still accept it.
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass
from pathlib import Path

import httpx

from app.core import store
from app.core.config import settings
from app.core.models import ClipOut, Job, JobStatus
from app.core.redact import redact
from app.services import captions, proc, renderer
from app.services.transcriber import Word

POST_RE = re.compile(r"^https?://(?:www\.|old\.|new\.|np\.|m\.)?reddit\.com/r/(\w{1,21})/comments/([a-z0-9]{3,12})(?:[/?#]|$)", re.I)
WORDS_PER_SECOND = 2.6  # reading pace for captions-only reels
MAX_WORDS = 400


class RedditError(RuntimeError):
    pass


@dataclass
class RedditPost:
    title: str
    body: str
    subreddit: str
    author: str
    url: str


def json_url(url: str) -> str:
    """The public JSON address of a Reddit post link (any reddit.com host), or RedditError."""
    m = POST_RE.match((url or "").strip())
    if not m:
        raise RedditError("Paste a Reddit post link like https://www.reddit.com/r/<sub>/comments/<id>/...")
    return f"https://www.reddit.com/r/{m.group(1)}/comments/{m.group(2)}/.json"


def client() -> httpx.Client:  # replaced in tests
    return httpx.Client(timeout=20, follow_redirects=True)


def fetch_post(url: str) -> RedditPost:
    api = json_url(url)
    try:
        with client() as c:
            res = c.get(api, params={"raw_json": 1, "limit": 1},
                        headers={"User-Agent": f"ReelCut/{settings.version} (local video app)"})
    except httpx.HTTPError as exc:
        raise RedditError(f"Could not reach Reddit: {exc}") from exc
    if res.status_code in (403, 404):
        raise RedditError("Reddit did not show this post (it may be private, removed or quarantined)")
    if res.status_code == 429:
        raise RedditError("Reddit is rate-limiting this computer. Try again in a minute.")
    if res.status_code >= 400:
        raise RedditError(f"Reddit said {res.status_code}")
    try:
        data = res.json()[0]["data"]["children"][0]["data"]
    except (ValueError, LookupError, TypeError) as exc:
        raise RedditError("This link did not return a Reddit post") from exc
    return RedditPost(title=str(data.get("title", "")).strip(), body=str(data.get("selftext", "")).strip(),
                      subreddit=str(data.get("subreddit", "")), author=str(data.get("author", "")),
                      url=api.removesuffix(".json"))


_MD = [
    (re.compile(r"!?\[([^\]]*)\]\([^)]*\)"), r"\1"),  # [text](link) -> text
    (re.compile(r"https?://\S+"), ""),
    (re.compile(r"^\s*(?:edit|update)\s*\d*\s*:.*$", re.I | re.M), ""),  # trailing "Edit:" notes
    (re.compile(r"^\s{0,3}(?:#{1,6}|>+|[-*+]|\d+\.)\s+", re.M), ""),  # headings, quotes, list markers
    (re.compile(r"(\*\*|__|~~|\*|`|\^)"), ""),
    (re.compile(r"&#x200B;|\u200b"), ""),
]


def clean(text: str) -> str:
    text = html.unescape(text or "")
    for pat, rep in _MD:
        text = pat.sub(rep, text)
    text = re.sub(r"\bTL;?DR\b:?", "In short:", text, flags=re.I)
    return re.sub(r"\s+", " ", text).strip()


def make_script(post: RedditPost, max_words: int = 170) -> str:
    """Title + body, cut at the last full sentence that fits ``max_words``."""
    title = clean(post.title)
    if title and title[-1] not in ".!?":
        title += "."
    words = f"{title} {clean(post.body)}".split()
    if not words:
        raise RedditError("This post has no text to read")
    max_words = max(20, min(max_words, MAX_WORDS))
    if len(words) <= max_words:
        return " ".join(words)
    cut = words[:max_words]
    for i in range(len(cut) - 1, max_words // 2, -1):
        if cut[i].endswith((".", "!", "?")):
            return " ".join(cut[: i + 1])
    return " ".join(cut).rstrip(",;:") + "…"


def timed_words(script: str, duration: float, lead: float = 0.15) -> list[Word]:
    """Spread the words over ``duration`` by length, with a short pause after each sentence."""
    tokens = script.split()
    if not tokens:
        return []
    weights = [len(t) + 2 + (4 if t.endswith((".", "!", "?")) else 0) for t in tokens]
    span = max(duration - lead - 0.2, 0.5)
    unit = span / sum(weights)
    out, t = [], lead
    for tok, w in zip(tokens, weights):
        out.append(Word(round(t, 3), round(t + w * unit, 3), tok))
        t += w * unit
    return out


def reading_seconds(script: str) -> float:
    return max(4.0, round(len(script.split()) / WORDS_PER_SECOND, 2))


def probe_duration(path: Path) -> float:
    res = proc.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                   capture_output=True, text=True, timeout=60)
    try:
        return float(res.stdout.strip())
    except ValueError as exc:
        raise RedditError(f"Could not read the length of {path.name}") from exc


def build_command(background: Path, out: Path, ass: Path | None, duration: float, voice: Path | None,
                  size: tuple[int, int] = (1080, 1920)) -> list[str]:
    w, h = size
    vf = f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1"
    if ass is not None:
        vf += f",subtitles='{renderer._escape_filter_path(ass)}'"
    audio = ["-i", str(voice)] if voice else ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
    return ["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", str(background), *audio,
            "-t", f"{duration:.2f}", "-filter_complex", vf + "[v]", "-map", "[v]", "-map", "1:a",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out)]


def render(script: str, title: str, background: Path, out: Path, voice: Path | None = None,
           style: captions.CaptionStyle = "karaoke") -> float:
    """Render the reel to ``out`` (plus .ass/.srt beside it) and return its length in seconds."""
    duration = probe_duration(voice) + 0.4 if voice else reading_seconds(script)
    words = timed_words(script, duration)
    ass = captions.write_ass(words, out.with_suffix(".ass"), style=style, position="middle", font_size=72,
                             max_words=3, title=title[:80] if title else None, title_seconds=3.0)
    captions.write_srt(words, out.with_suffix(".srt"))
    proc.run(build_command(background, out, ass, duration, voice), check=True)
    return duration


def run_job(job: Job, url: str, background: Path, use_voice: bool = False, max_words: int = 170,
            style: captions.CaptionStyle = "karaoke") -> Job:
    """Background task behind POST /reddit/reel: the reel becomes clip 0 of ``job``."""
    from app.core import slots

    with slots.job_slot(job):
        return _run_job(job, url, background, use_voice, max_words, style)


def _run_job(job: Job, url: str, background: Path, use_voice: bool, max_words: int,
             style: captions.CaptionStyle) -> Job:
    warnings: list[str] = []
    try:
        store.update(job, status=JobStatus.downloading, progress=10, message="Reading the Reddit post")
        post = fetch_post(url)
        script = make_script(post, max_words)
        store.update(job, title=f"r/{post.subreddit}: {post.title}"[:120], status=JobStatus.rendering, progress=40,
                     message="Making the reel")
        voice_path = None
        if use_voice:
            from app.services import voice

            try:
                voice_path = voice.speak(script)
            except voice.VoiceError as exc:
                warnings.append(f"captions only: {exc}")
        out = store.job_dir(job.id) / "clips" / "clip_0.mp4"
        out.parent.mkdir(parents=True, exist_ok=True)
        duration = render(script, clean(post.title), background, out, voice_path, style)
        clip = ClipOut(index=0, start=0, end=round(duration, 2), score=0, text=script, title=clean(post.title)[:100],
                       description=f"From r/{post.subreddit}", hashtags=["#reddit", f"#{post.subreddit}"[:30]],
                       video_url=f"/jobs/{job.id}/clips/0/video", srt_url=f"/jobs/{job.id}/clips/0/srt")
        msg = "Done" + (f" ({'; '.join(warnings)})" if warnings else "")
        return store.update(job, status=JobStatus.done, progress=100, clips=[clip], message=msg)
    except Exception as exc:  # noqa: BLE001 - report any failure on the job
        return store.update(job, status=JobStatus.failed, error=redact(exc) or type(exc).__name__, message="Failed")
