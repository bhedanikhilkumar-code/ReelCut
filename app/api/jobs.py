"""Jobs API: submit a link or upload, poll progress, review, download clips."""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field, ValidationError

from app import pipeline
from app.core import store, uploads
from app.core.config import settings
from app.core.models import (
    ClipSpan,
    EditRequest,
    InstagramPublishRequest,
    Job,
    JobCreate,
    JobOptions,
    JobPatch,
    JobStatus,
    PlaylistCreate,
    PlaylistJobs,
    PublishRequest,
    RenderRequest,
    ReselectRequest,
)
from app.core.redact import redact
from app.services import downloader, instagram, publisher
from app.services.downloader import is_supported_url

router = APIRouter(prefix="/jobs", tags=["jobs"])
ALLOWED_UPLOADS = {".mp4", ".mov", ".mkv", ".webm"}


def _get(job_id: str) -> Job:
    job = store.get(job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    return job


@router.get("", response_model=list[Job])
def list_jobs(limit: int = 10, collection: str | None = None) -> list[Job]:
    """Recent jobs, newest first (shown as "Recent" in the web UI); filter by ``collection``."""
    if collection:
        return [j for j in store.recent(500) if j.collection == collection][: max(1, min(limit, 50))]
    return store.recent(max(1, min(limit, 50)))


@router.get("/collections")
def list_collections() -> list[str]:
    return sorted({j.collection for j in store.recent(500) if j.collection})


@router.post("", response_model=Job, status_code=202)
def create_job(body: JobCreate, tasks: BackgroundTasks) -> Job:
    if not is_supported_url(body.url):
        raise HTTPException(422, "Please send a video link (YouTube, Vimeo, Twitch, Loom, a direct .mp4 ...)")
    job = store.create(body.url, JobOptions(**body.model_dump(exclude={"url"})))
    tasks.add_task(pipeline.run, job)
    return job


@router.post("/playlist", response_model=PlaylistJobs, status_code=202)
def create_playlist_jobs(body: PlaylistCreate, tasks: BackgroundTasks) -> PlaylistJobs:
    """Start one job per video in a playlist (up to ``max_videos``)."""
    pid = downloader.playlist_id(body.url)
    if pid is None:
        raise HTTPException(422, "Please send a YouTube playlist link (with list=...)")
    try:
        videos = downloader.list_playlist(body.url, body.max_videos)
    except downloader.DownloadError as exc:
        raise HTTPException(502, str(exc)) from exc
    if not videos:
        raise HTTPException(404, "No public videos found in this playlist")
    opts = JobOptions(**body.model_dump(exclude={"url", "max_videos"}))
    jobs = []
    for v in videos:
        job = store.create(v["url"], opts)
        store.update(job, title=v["title"])
        tasks.add_task(pipeline.run, job)
        jobs.append(job)
    return PlaylistJobs(playlist_id=pid, jobs=jobs)


@router.post("/upload", response_model=Job, status_code=202)
def upload_job(
    tasks: BackgroundTasks,
    file: UploadFile = File(...),
    options: str = Form("{}", description="JobOptions as JSON"),
) -> Job:
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_UPLOADS:
        raise HTTPException(422, f"Unsupported file type {suffix or '?'}; use {sorted(ALLOWED_UPLOADS)}")
    try:
        opts = JobOptions.model_validate_json(options)
    except ValidationError as exc:
        raise HTTPException(422, exc.errors(include_url=False)) from exc
    job = store.create(f"upload:{file.filename}", opts)
    try:
        pipeline.save_upload(job, uploads.LimitedReader(file.file, settings.max_upload_mb), file.filename or "upload.mp4")
    except uploads.UploadTooLarge as exc:
        shutil.rmtree(store.job_dir(job.id), ignore_errors=True)
        store.forget(job.id)
        raise HTTPException(413, str(exc)) from exc
    store.update(job, title=Path(file.filename or "upload").stem)
    tasks.add_task(pipeline.run, job)
    return job


@router.get("/{job_id}", response_model=Job)
def get_job(job_id: str) -> Job:
    return _get(job_id)


@router.patch("/{job_id}", response_model=Job)
def patch_job(job_id: str, body: JobPatch) -> Job:
    """Rename a project or its clips, or file it in a collection."""
    job = _get(job_id)
    if body.title is not None:
        job.title = body.title.strip() or job.title
    if body.collection is not None:
        job.collection = body.collection.strip() or None
    for n, title in body.clip_titles.items():
        if 0 <= n < len(job.clips):
            job.clips[n].title = title.strip()[:120] or job.clips[n].title
    return store.update(job)


@router.get("/{job_id}/zip")
def job_zip(job_id: str) -> Response:
    """Every clip, subtitle, thumbnail and post text of a job in one ZIP."""
    from app.services import exporters

    job = _get(job_id)
    if not job.clips or not (store.job_dir(job.id) / "clips").exists():
        raise HTTPException(404, "No clips rendered yet")
    data = exporters.job_zip(job, store.job_dir(job.id))
    return Response(data, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="reelcut_{job.id}.zip"'})


@router.get("/{job_id}/export.{fmt}")
def export_timeline(job_id: str, fmt: str) -> PlainTextResponse:
    """The clips as an edit for Premiere / DaVinci Resolve (``edl``) or Final Cut / Resolve (``fcpxml``)."""
    from app.services import exporters

    job = _get(job_id)
    if fmt not in ("edl", "fcpxml"):
        raise HTTPException(404, "Use export.edl or export.fcpxml")
    if not job.clips:
        raise HTTPException(404, "No clips yet")
    src = pipeline._source_path(job)
    fps = exporters.probe_fps(src)
    spans = [(c.start, c.end, c.title or f"Clip {c.index + 1}") for c in job.clips]
    if fmt == "edl":
        body, mt = exporters.edl(job.title, spans, fps), "text/plain"
    else:
        tr = store.job_dir(job.id) / "transcript.json"
        import json as _json

        dur = _json.loads(tr.read_text(encoding="utf-8"))["duration"] if tr.exists() else max(c.end for c in job.clips)
        body, mt = exporters.fcpxml(job.title, src, dur, spans, fps), "application/xml"
    return PlainTextResponse(body, media_type=mt,
                             headers={"Content-Disposition": f'attachment; filename="reelcut_{job.id}.{fmt}"'})


@router.get("/{job_id}/transcript")
def get_transcript(job_id: str) -> FileResponse:
    """Word-timed transcript (used by text-based trimming; also a transcript download)."""
    path = store.job_dir(_get(job_id).id) / "transcript.json"
    if not path.exists():
        raise HTTPException(404, "No transcript yet")
    return FileResponse(path, media_type="application/json", filename=f"reelcut_{job_id}_transcript.json")


@router.post("/{job_id}/reselect", response_model=Job, status_code=202)
def reselect_job(job_id: str, body: ReselectRequest, tasks: BackgroundTasks) -> Job:
    """Find clips again on the same transcript, e.g. with a new prompt ("clips about pricing")."""
    job = _get(job_id)
    if job.status not in (JobStatus.awaiting_review, JobStatus.done):
        raise HTTPException(409, f"Job is {job.status.value}; wait until clips are suggested")
    if not (store.job_dir(job.id) / "transcript.json").exists():
        raise HTTPException(409, "No transcript for this job")
    changes = {k: v for k, v in body.model_dump().items() if v is not None}
    if body.clip_prompt == "":
        changes["clip_prompt"] = None
    try:
        job.options = JobOptions(**{**job.options.model_dump(), **changes})
    except ValidationError as exc:
        raise HTTPException(422, exc.errors(include_url=False)) from exc
    store.update(job, status=JobStatus.selecting, message="Finding new moments")
    tasks.add_task(pipeline.reselect, job)
    return job


@router.post("/{job_id}/edit", status_code=202)
def chat_edit(job_id: str, body: EditRequest, tasks: BackgroundTasks) -> dict:
    """Edit by asking ("remove silences, add emoji, make it square"): changes options and re-renders."""
    from app.services import chat_edit as ce

    job = _get(job_id)
    if job.status not in (JobStatus.awaiting_review, JobStatus.done):
        raise HTTPException(409, f"Job is {job.status.value}; wait until clips are ready")
    current = job.options.model_dump(mode="json")
    changes = ce.parse(body.instruction, current)
    if not changes:
        raise HTTPException(422, "I could not turn that into an edit. Try: remove silences, add zoom, square, bigger captions.")
    try:
        job.options = JobOptions(**{**current, **changes})
    except ValidationError as exc:
        raise HTTPException(422, exc.errors(include_url=False)) from exc
    spans = [ClipSpan(start=c.start, end=c.end, title=c.title, cuts=c.cuts, crop_x=c.crop_x) for c in job.clips]
    store.update(job, status=JobStatus.rendering, message="Applying your edit")
    tasks.add_task(pipeline.run_render, job, spans)
    return {"changes": changes, "job": job.model_dump(mode="json")}


@router.post("/{job_id}/ideas")
def video_ideas(job_id: str) -> list[dict]:
    """Next video ideas with hooks and short scripts, from this video's transcript."""
    import json as _json

    from app.services import chat_edit as ce

    job = _get(job_id)
    tr = store.job_dir(job.id) / "transcript.json"
    text = " ".join(s["text"] for s in _json.loads(tr.read_text(encoding="utf-8"))["segments"]) if tr.exists() else ""
    return ce.ideas([c.title or "" for c in job.clips], text or " ".join(c.text for c in job.clips), job.options.language)


@router.post("/{job_id}/render", response_model=Job, status_code=202)
def render_job(job_id: str, body: RenderRequest, tasks: BackgroundTasks) -> Job:
    job = _get(job_id)
    if job.status not in (JobStatus.awaiting_review, JobStatus.done):
        raise HTTPException(409, f"Job is {job.status.value}; wait until clips are suggested")
    if body.clips:
        for c in body.clips:
            if c.end <= c.start:
                raise HTTPException(422, "Each clip needs end > start")
    store.update(job, status=JobStatus.rendering, message="Queued for rendering")
    tasks.add_task(pipeline.run_render, job, body.clips)
    return job


def _clip_file(job_id: str, n: int, ext: str) -> Path:
    job = _get(job_id)
    path = store.job_dir(job.id) / "clips" / f"clip_{n}.{ext}"
    if not path.exists():
        raise HTTPException(404, "Clip not rendered yet")
    return path


@router.get("/{job_id}/clips/{n}/video")
def clip_video(job_id: str, n: int) -> FileResponse:
    return FileResponse(_clip_file(job_id, n, "mp4"), media_type="video/mp4", filename=f"reelcut_{job_id}_{n}.mp4")


@router.get("/{job_id}/clips/{n}/srt")
def clip_srt(job_id: str, n: int) -> FileResponse:
    return FileResponse(_clip_file(job_id, n, "srt"), media_type="application/x-subrip", filename=f"reelcut_{job_id}_{n}.srt")


@router.get("/{job_id}/clips/{n}/thumb")
def clip_thumb(job_id: str, n: int) -> FileResponse:
    return FileResponse(_clip_file(job_id, n, "jpg"), media_type="image/jpeg", filename=f"reelcut_{job_id}_{n}.jpg")


@router.post("/{job_id}/clips/{n}/share", response_model=Job)
def share_clip(job_id: str, n: int, request: Request) -> Job:
    """Make a share page for one clip (download + embed). Others can open it when this server is reachable."""
    from app.services import sharing

    job = _get(job_id)
    if n < 0 or n >= len(job.clips):
        raise HTTPException(404, "No such clip")
    _clip_file(job_id, n, "mp4")
    base = (settings.public_url or str(request.base_url)).rstrip("/")
    job.clips[n].share_url = f"{base}/share/{sharing.create(job.id, n)}"
    return store.update(job)


@router.get("/{job_id}/stats")
def job_stats(job_id: str) -> dict:
    """Views, likes and comments of this job's clips that are on YouTube."""
    job = _get(job_id)
    try:
        stats = publisher.video_stats([c.youtube_url for c in job.clips if c.youtube_url])
    except publisher.PublishError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {str(c.index): stats.get(c.youtube_url) for c in job.clips if c.youtube_url}


@router.post("/{job_id}/clips/{n}/drive", response_model=Job)
def save_to_drive(job_id: str, n: int) -> Job:
    """Save one clip to Google Drive (folder ReelCut)."""
    job = _get(job_id)
    path = _clip_file(job_id, n, "mp4")
    try:
        link = publisher.drive_upload(path, f"{(job.clips[n].title or 'clip')[:80]}.mp4")
    except publisher.PublishError as exc:
        raise HTTPException(409, str(exc)) from exc
    job.clips[n].social_urls = {**(job.clips[n].social_urls or {}), "drive": link}
    return store.update(job)


@router.get("/trends/youtube")
def youtube_trends(region: str = "IN") -> list[dict]:
    """Popular YouTube videos in a region, for clip ideas."""
    try:
        return publisher.trending(region.upper()[:2])
    except publisher.PublishError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/{job_id}/clips/{n}/publish", response_model=Job)
def publish_clip(job_id: str, n: int, body: PublishRequest) -> Job:
    """Upload one rendered clip to the connected YouTube channel as a Short."""
    return _post(job_id, n, "youtube", privacy=body.privacy)


@router.post("/{job_id}/clips/{n}/instagram", response_model=Job)
def publish_instagram(job_id: str, n: int, body: InstagramPublishRequest) -> Job:
    """Upload one rendered clip to the connected Instagram account as a Reel."""
    return _post(job_id, n, "instagram")


@router.post("/{job_id}/clips/{n}/post/{platform}", response_model=Job)
def post_clip(job_id: str, n: int, platform: str, account: str | None = None) -> Job:
    """Post one clip now to any connected platform (see GET /schedule/platforms)."""
    return _post(job_id, n, platform, account)


def _post(job_id: str, n: int, platform: str, account: str | None = None, **kw) -> Job:
    from app.services import posting

    job = _get(job_id)
    if n < 0 or n >= len(job.clips):
        raise HTTPException(404, "No such clip")
    try:
        posting.post(job, n, platform, account, **kw)
    except posting.PostError as exc:
        msg = redact(exc)
        code = 409 if "not connected" in msg else 404 if "not rendered" in msg or "No such" in msg else 422
        raise HTTPException(code, msg + (". Use Connect at the top of the page." if code == 409 else "")) from exc
    except (publisher.PublishError, instagram.InstagramError) as exc:
        raise HTTPException(502, redact(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - social APIs raise their own errors
        raise HTTPException(502, redact(exc)) from exc
    return _get(job_id)


def _save_asset(file: UploadFile, dest: Path) -> Path:
    """Save a music / font / media upload, refusing files over REELCUT_MAX_ASSET_MB."""
    try:
        return uploads.save(file.file, dest, settings.max_asset_mb)
    except uploads.UploadTooLarge as exc:
        raise HTTPException(413, str(exc)) from exc


music_router = APIRouter(prefix="/music", tags=["music"])


@music_router.get("")
def list_music() -> list[str]:
    return sorted(p.name for p in pipeline.music_dir().iterdir() if p.suffix.lower() in pipeline.MUSIC_EXTS)


@music_router.post("", status_code=201)
def upload_music(file: UploadFile = File(...)) -> dict:
    name = Path(file.filename or "").name
    if Path(name).suffix.lower() not in pipeline.MUSIC_EXTS:
        raise HTTPException(422, f"Use one of {sorted(pipeline.MUSIC_EXTS)}")
    _save_asset(file, pipeline.music_dir() / name)
    return {"name": name}


fonts_router = APIRouter(prefix="/fonts", tags=["fonts"])


@fonts_router.get("")
def list_fonts() -> list[str]:
    from app.services import fonts

    return fonts.list_fonts()


@fonts_router.post("", status_code=201)
def upload_font(file: UploadFile = File(...)) -> dict:
    from app.services import fonts

    name = Path(file.filename or "").name
    if Path(name).suffix.lower() not in fonts.FONT_EXTS:
        raise HTTPException(422, "Use a .ttf or .otf font file")
    path = _save_asset(file, fonts.fonts_dir() / name)
    family = fonts.family_name(path)
    if not family:
        path.unlink(missing_ok=True)
        raise HTTPException(422, "This file does not look like a font")
    return {"name": name, "family": family}


media_router = APIRouter(prefix="/media", tags=["media"])


@media_router.get("")
def list_media() -> list[str]:
    from app.services import media

    return media.list_media()


@media_router.post("", status_code=201)
def upload_media(file: UploadFile = File(...)) -> dict:
    from app.services import media

    name = Path(file.filename or "").name
    if Path(name).suffix.lower() not in media.MEDIA_EXTS:
        raise HTTPException(422, f"Use one of {sorted(media.MEDIA_EXTS)}")
    _save_asset(file, media.media_dir() / name)
    return {"name": name}


@media_router.delete("/{name}")
def delete_media(name: str) -> dict:
    from app.services import media

    path = media.media_path(name)
    if path is None:
        raise HTTPException(404, "No such file")
    path.unlink()
    return {"deleted": name}


presets_router = APIRouter(prefix="/presets", tags=["presets"])


@presets_router.get("")
def list_presets() -> dict:
    from app.services import media

    return media.load_presets()


@presets_router.put("/{name}")
def save_preset(name: str, body: JobOptions) -> dict:
    """Save the current settings (caption style, brand kit, Pro switches) under a name."""
    from app.services import media

    try:
        return media.save_preset(name, body.model_dump(mode="json"))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@presets_router.delete("/{name}")
def delete_preset(name: str) -> dict:
    from app.services import media

    return media.delete_preset(name)


share_router = APIRouter(prefix="/share", tags=["share"])


def _shared(token: str):
    from app.services import sharing

    found = sharing.resolve(token)
    if found is None:
        raise HTTPException(404, "This share link was removed")
    job = _get(found[0])
    if found[1] >= len(job.clips):
        raise HTTPException(404, "Clip not found")
    return job, found[1]


@share_router.get("/{token}", response_class=HTMLResponse)
def share_page(token: str, request: Request) -> str:
    from app.services import sharing

    job, n = _shared(token)
    base = (settings.public_url or str(request.base_url)).rstrip("/")
    return sharing.page(job.clips[n].title or job.title, token, base, job.options.aspect.replace(":", " / "))


@share_router.get("/{token}/embed", response_class=HTMLResponse)
def share_embed(token: str, request: Request) -> str:
    from app.services import sharing

    _shared(token)
    return sharing.embed(token, (settings.public_url or str(request.base_url)).rstrip("/"))


@share_router.get("/{token}/video")
def share_video(token: str, download: int = 0) -> FileResponse:
    job, n = _shared(token)
    path = _clip_file(job.id, n, "mp4")
    return FileResponse(path, media_type="video/mp4", filename=f"{(job.clips[n].title or 'clip')[:60]}.mp4" if download else None)


@share_router.delete("/{token}")
def share_revoke(token: str) -> dict:
    from app.services import sharing

    sharing.revoke(token)
    return {"revoked": token}


schedule_router = APIRouter(prefix="/schedule", tags=["schedule"])


class ScheduleCreate(BaseModel):
    job_id: str
    n: int = Field(ge=0)
    platform: str
    when: str  # ISO time with timezone, e.g. 2026-12-12T18:30:00+05:30
    account: str | None = None


@schedule_router.get("")
def list_schedule() -> list[dict]:
    from app.services import scheduler

    return sorted(scheduler.load(), key=lambda i: i["when"])


@schedule_router.get("/platforms")
def list_platforms() -> list[str]:
    from app.services import posting

    return sorted(posting.PLATFORMS)


@schedule_router.post("", status_code=201)
def add_schedule(body: ScheduleCreate) -> dict:
    from app.services import scheduler

    job = _get(body.job_id)
    if body.n >= len(job.clips):
        raise HTTPException(404, "No such clip")
    try:
        return scheduler.add(job.id, body.n, body.platform, body.when, body.account)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@schedule_router.delete("/{item_id}")
def cancel_schedule(item_id: str) -> dict:
    from app.services import scheduler

    if not scheduler.cancel(item_id):
        raise HTTPException(404, "Nothing scheduled with that id")
    return {"cancelled": item_id}


watch_router = APIRouter(prefix="/watch", tags=["watch"])


class WatchCreate(BaseModel):
    url: str = Field(max_length=2048)
    every_minutes: int = Field(60, ge=15, le=1440)
    options: JobOptions = JobOptions()


@watch_router.get("")
def list_watches() -> list[dict]:
    from app.services import watcher

    return [{k: v for k, v in w.items() if k != "seen"} for w in watcher.load()]


@watch_router.post("", status_code=201)
def add_watch(body: WatchCreate) -> dict:
    from app.services import watcher

    if not is_supported_url(body.url):
        raise HTTPException(422, "Paste a channel or playlist link")
    try:
        item = watcher.add(body.url, body.options.model_dump(mode="json"), body.every_minutes)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {k: v for k, v in item.items() if k != "seen"}


@watch_router.delete("/{item_id}")
def remove_watch(item_id: str) -> dict:
    from app.services import watcher

    watcher.remove(item_id)
    return {"removed": item_id}


accounts_router = APIRouter(prefix="/accounts", tags=["accounts"])


class AccountCreate(BaseModel):
    name: str = Field("main", max_length=40)
    fields: dict[str, str]


@accounts_router.get("")
def list_accounts() -> dict:
    """Connected account names per platform (never the tokens)."""
    from app.services import social

    out: dict = social.accounts()
    for platform, names in (("youtube", publisher.accounts()), ("instagram", instagram.accounts())):
        if names:
            out[platform] = names
    out["_fields"] = {**social.FIELDS, "instagram": ["token"]}
    return out


def _platform_accounts(platform: str) -> list[str]:
    from app.services import social

    if platform == "youtube":
        return publisher.accounts()
    if platform == "instagram":
        return instagram.accounts()
    return social.accounts(platform)


@accounts_router.get("/{platform}")
def list_platform_accounts(platform: str) -> list[str]:
    return _platform_accounts(platform)


@accounts_router.post("/{platform}", status_code=201)
def add_account(platform: str, body: AccountCreate) -> list[str]:
    """Add a named account. YouTube channels connect with Google sign-in instead (GET /youtube/connect?account=)."""
    from app.services import social

    if platform == "youtube":
        raise HTTPException(422, "Connect YouTube channels with Google sign-in: /youtube/connect?account=NAME")
    try:
        if platform == "instagram":
            instagram.connect(body.fields.get("token", ""), body.fields.get("app_id") or None,
                              body.fields.get("app_secret") or None, name=body.name)
        else:
            social.save_account(platform, body.name, body.fields)
    except (social.SocialError, instagram.InstagramError) as exc:
        raise HTTPException(422, redact(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - network problems reaching Instagram
        raise HTTPException(502, redact(exc)) from exc
    return _platform_accounts(platform)


@accounts_router.delete("/{platform}/{name}")
def remove_account(platform: str, name: str) -> list[str]:
    from app.services import social

    if platform == "youtube":
        publisher.disconnect(name)
    elif platform == "instagram":
        instagram.disconnect(name)
    else:
        social.delete_account(platform, name)
    return _platform_accounts(platform)


@accounts_router.post("/keys/pexels", status_code=204)
def set_pexels_key(body: dict) -> Response:
    """Save a Pexels API key for stock B-roll (kept in .env-style settings for this run and in storage)."""
    key = str(body.get("key", "")).strip()
    if not key:
        raise HTTPException(422, "Paste your Pexels API key")
    settings.pexels_key = key
    (settings.storage_dir / "pexels.key").write_text(key, encoding="utf-8")
    return Response(status_code=204)


reddit_router = APIRouter(prefix="/reddit", tags=["reddit"])


class RedditReel(BaseModel):
    url: str = Field(..., max_length=2048)
    background: str = Field(..., max_length=200, description="A video in your media library (GET /media)")
    voice: bool = False  # read aloud with Piper when installed; captions only otherwise
    max_words: int = Field(170, ge=20, le=400)
    caption_style: Literal["karaoke", "boxed", "minimal", "hormozi", "beast", "pop", "neon", "single"] = "karaoke"


@reddit_router.post("/reel", response_model=Job, status_code=202)
def reddit_reel(body: RedditReel, tasks: BackgroundTasks) -> Job:
    """Turn a public Reddit post into a captioned reel over your own background video (Pro C19)."""
    from app.services import media, reddit

    try:
        reddit.json_url(body.url)
    except reddit.RedditError as exc:
        raise HTTPException(422, str(exc)) from exc
    bg = media.media_path(body.background)
    if bg is None or not media.is_video(bg):
        raise HTTPException(422, "Pick a background video from your media library first")
    job = store.create(f"reddit:{body.url}", JobOptions())
    store.update(job, title="Reddit post")
    tasks.add_task(reddit.run_job, job, body.url, bg, body.voice, body.max_words, body.caption_style)
    return job
