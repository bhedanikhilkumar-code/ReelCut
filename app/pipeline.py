"""End-to-end ReelCut pipeline: ingest -> transcribe -> select -> render."""
from __future__ import annotations

import logging
import shutil
from pathlib import Path
from typing import cast

from app.core import logs, slots, store
from app.core.config import settings
from app.core.models import ClipOut, ClipSpan, Job, JobStatus
from app.core.redact import redact
from app.services import (
    audio,
    captions,
    downloader,
    editing,
    face_tracker,
    media,
    metadata,
    pro,
    renderer,
    selector,
    vocab,
)
from app.services.ai_picker import pick_clips
from app.services.selector import Clip
from app.services.transcriber import Transcript, transcribe

log = logging.getLogger(__name__)


# Leftovers of an interrupted download or conversion; safe to delete when a job fails.
PARTIAL_PATTERNS = ("*.part", "*.part-Frag*", "*.ytdl", "*.temp.*", "source.f*.*", "upload.*")


def cleanup_partials(job: Job) -> None:
    """Remove half-downloaded / half-converted files so a failed job does not waste disk."""
    try:
        d = store.job_dir(job.id)
        for pattern in PARTIAL_PATTERNS:
            for f in d.glob(pattern):
                if f.is_file():
                    f.unlink(missing_ok=True)
        clips = d / "clips"
        if clips.is_dir():
            for f in clips.glob("*.tmp*"):
                f.unlink(missing_ok=True)
    except OSError:  # pragma: no cover - best effort
        log.warning("Could not clean up temporary files for job %s", job.id)


def _fail(job: Job, exc: BaseException, what: str) -> Job:
    log.exception("%s for job %s failed", what, job.id)
    cleanup_partials(job)
    return store.update(job, status=JobStatus.failed, error=redact(exc) or type(exc).__name__, message="Failed")


def _source_path(job: Job) -> Path:
    return store.job_dir(job.id) / "source.mp4"


def analyse(job: Job) -> Job:
    """Download (if needed), transcribe and pick clips."""
    d = store.job_dir(job.id)
    src = _source_path(job)
    opts = job.options

    if not src.exists():
        store.update(job, status=JobStatus.downloading, progress=5, message="Downloading video")
        result = downloader.download_video(job.source, d)
        store.update(job, title=result.title)

    store.update(job, status=JobStatus.transcribing, progress=25, message="Transcribing speech")
    wav = audio.extract_wav(src, d / "audio.wav")
    hint = vocab.prompt(opts.vocabulary)
    transcript = transcribe(wav, language=opts.language, model_size=settings.whisper_model,
                            **({"initial_prompt": hint} if hint else {}))
    transcript = vocab.fix_transcript(transcript, opts.vocabulary)
    transcript.to_json(d / "transcript.json")
    energy = audio.loudness_per_second(wav)

    store.update(job, status=JobStatus.selecting, progress=55, message="Finding the best moments")
    return select(job, transcript, energy)


def select(job: Job, transcript: Transcript, energy: list[float]) -> Job:
    """Pick clips (honouring clip type, prompt and signal) and score their viral potential."""
    opts = job.options
    vis = visual_signals(job) if opts.clip_signal in ("visual", "faces") else None
    clips, method = pick_clips(transcript, opts.clips, opts.min_len, opts.max_len, energy,
                               clip_type=opts.clip_type, prompt=opts.clip_prompt, signal=opts.clip_signal, visual=vis)
    outs = []
    for i, c in enumerate(clips):
        meta = metadata.generate_meta(c.text, transcript.language)
        viral = selector.viral_breakdown(c.text, c.end - c.start, audio.window_energy(energy, c.start, c.end))
        outs.append(ClipOut(index=i, start=c.start, end=c.end, score=c.score, text=c.text, viral=viral, **meta.as_dict()))
    store.update(job, clips=outs, method=method)
    return job


def visual_signals(job: Job):
    """Motion / cut / face samples for the job's source (cached in visual.json); None when they cannot be read."""
    from app.services import visual

    cache = store.job_dir(job.id) / "visual.json"
    try:
        if cache.exists():
            return visual.VisualSignals.load(cache)
        vis = visual.analyse(_source_path(job))
        if vis.motion:
            vis.save(cache)
        return vis
    except Exception as exc:  # noqa: BLE001 - visual signals are a bonus; text picking still works
        log.warning("Visual signals unavailable for job %s: %s", job.id, exc)
        return None


def reselect(job: Job) -> Job:
    """Run clip picking again on the saved transcript (new prompt, type or count)."""
    with logs.job_context(job.id):
        return _reselect(job)


def _reselect(job: Job) -> Job:
    try:
        d = store.job_dir(job.id)
        transcript = Transcript.from_json(d / "transcript.json")
        wav = d / "audio.wav"
        energy = audio.loudness_per_second(wav) if wav.exists() else []
        store.update(job, status=JobStatus.selecting, progress=55, message="Finding new moments")
        select(job, transcript, energy)
        return store.update(job, status=JobStatus.awaiting_review, progress=60,
                            message="Review the suggested clips, then render")
    except Exception as exc:  # noqa: BLE001
        return _fail(job, exc, "Reselect")


def render(job: Job, spans: list[ClipSpan] | None = None) -> Job:
    """Render the job's clips (or user-edited ``spans``)."""
    d = store.job_dir(job.id)
    opts = job.options
    transcript = Transcript.from_json(d / "transcript.json")

    if spans:
        old = {(round(c.start, 2), round(c.end, 2)): c for c in job.clips}
        clips = []
        for i, s in enumerate(spans):
            text = " ".join(seg.text for seg in transcript.segments if seg.end > s.start and seg.start < s.end)
            meta = metadata.generate_meta(text, transcript.language)
            if s.title:
                meta.title = s.title
            prev = old.get((round(s.start, 2), round(s.end, 2)))
            clips.append(ClipOut(index=i, start=s.start, end=s.end, score=prev.score if prev else 0, text=text, cuts=s.cuts,
                                 crop_x=s.crop_x, viral=prev.viral if prev else None, **meta.as_dict()))
        job.clips = clips

    store.update(job, status=JobStatus.rendering, progress=70, message="Rendering clips")
    w, h = renderer.output_size(opts.aspect, opts.resolution)
    out_dir = d / "clips"
    out_dir.mkdir(exist_ok=True)
    music = music_path(opts.music) if opts.music else None
    if opts.music and music is None:
        raise FileNotFoundError(f"Music track not found: {opts.music}")
    warnings: list[str] = []
    for n, clip in enumerate(job.clips):
        layout, crop_x, track = _framing(job, opts, clip)
        words = captions.clip_words(transcript, clip.start, clip.end)
        plan = pro.plan_clip(opts, words, clip.start, clip.end, clip.cuts)
        extra = pro.caption_extras(opts, plan, out_dir, n)
        warnings += [w for w in plan.warnings if w not in warnings]
        if opts.broll:
            from app.services import broll

            ovs, warn = broll.plan(plan.words, plan.duration, opts.broll_source, h > w)
            plan.fx.overlays[:0] = ovs  # under logo and emoji
            warnings += [x for x in warn if x not in warnings]
        if opts.voiceover and clip.title:
            from app.services import voice

            try:
                plan.fx.sfx.insert(0, (voice.speak(_hook(clip.title, opts) or clip.title), 0.2))
            except voice.VoiceError as exc:
                warnings += [str(exc)] if str(exc) not in warnings else []
        pro.brand_fx(opts, plan)
        words, fx = plan.words, plan.fx
        if track:
            fx.track = [(t2, x) for t, x in track if (t2 := editing.remap_time(t, plan.keep)) is not None]
        if layout == "split":
            fx.split_video = media.media_path(opts.split_video)
        if opts.caption_script == "roman":
            words = captions.romanize_words(words)
        ass = None
        if opts.caption_style != "none":
            ass = captions.write_ass(
                words, out_dir / f"clip_{n}.ass", width=w, height=h, style=opts.caption_style,
                position=opts.caption_position, font_size=opts.font_size,
                title=_hook(clip.title, opts) if opts.hook_title else None, **extra,
            )
        captions.write_srt(words, out_dir / f"clip_{n}.srt")
        renderer.render_clip(_source_path(job), out_dir / f"clip_{n}.mp4", clip.start, clip.end, ass,
                             aspect=opts.aspect, layout=cast(renderer.Layout, layout), crop_x=crop_x,
                             music=music, music_volume=opts.music_volume, fx=fx)
        if opts.intro_text or opts.outro_text or opts.intro_media or opts.outro_media:
            pro.add_cards(opts, out_dir / f"clip_{n}.mp4", (w, h), fx.fontsdir)
        if opts.thumbnail:
            from app.services import thumbnail

            at = clip.start + thumbnail.best_time(_source_path(job), clip.start, clip.end)
            thumbnail.make_thumbnail(_source_path(job), out_dir / f"clip_{n}.jpg", at, (w, h), _hook(clip.title, opts),
                                     opts.aspect, layout, crop_x, opts.brand_color)
            clip.thumb_url = f"/jobs/{job.id}/clips/{n}/thumb"
        if opts.platform_posts:
            clip.posts = metadata.platform_posts(clip.title or "", clip.description or "", clip.hashtags,
                                                 clip.text, transcript.language)
        clip.layout = layout
        clip.video_url = f"/jobs/{job.id}/clips/{n}/video"
        clip.srt_url = f"/jobs/{job.id}/clips/{n}/srt"
        store.update(job, progress=70 + int(30 * (n + 1) / len(job.clips)), message=f"Rendered clip {n + 1}")

    return store.update(job, status=JobStatus.done, progress=100, message="Done" + (f" ({'; '.join(warnings)})" if warnings else ""))


def _framing(job: Job, opts, clip: ClipOut) -> tuple[str, float, list]:
    """(renderer layout, crop x, tracking samples) for one clip."""
    src = _source_path(job)
    if clip.crop_x is not None:  # manual reframe from the review step
        return (opts.layout if opts.layout in ("split", "square") else "crop"), clip.crop_x, []
    if opts.layout in ("track", "motion"):
        pts = face_tracker.track(src, clip.start, clip.end, mode="face" if opts.layout == "track" else "motion")
        if pts:
            return "crop", pts[0][1], pts
        found, x = face_tracker.choose_layout(src, clip.start, clip.end)
        return found, x, []
    if opts.layout in ("split", "square"):
        _, x = face_tracker.choose_layout(src, clip.start, clip.end)
        return opts.layout, x, []
    if opts.layout in ("auto", "crop"):
        found, x = face_tracker.choose_layout(src, clip.start, clip.end)
        return ((found, x) if opts.layout == "auto" or found == "crop" else ("card", 0.5)) + ([],)
    return opts.layout, 0.5, []


MUSIC_EXTS = {".mp3", ".m4a", ".wav", ".aac", ".ogg"}


def music_dir() -> Path:
    d = settings.storage_dir / "music"
    d.mkdir(parents=True, exist_ok=True)
    return d


def music_path(name: str) -> Path | None:
    path = music_dir() / Path(name).name  # no path traversal
    return path if path.exists() and path.suffix.lower() in MUSIC_EXTS else None


def _notify(job: Job) -> Job:
    from app.services import webhooks

    if job.status in (JobStatus.done, JobStatus.failed, JobStatus.awaiting_review):
        webhooks.notify(job, f"job.{job.status.value}")
    return job


def run(job: Job) -> Job:
    with logs.job_context(job.id), slots.job_slot(job):
        return _run(job)


def _run(job: Job) -> Job:
    log.info("Job started: %s", job.source)
    try:
        analyse(job)
        if job.options.review:
            return _notify(store.update(job, status=JobStatus.awaiting_review, progress=60,
                                        message="Review the suggested clips, then render"))
        return _notify(render(job))
    except Exception as exc:  # noqa: BLE001 - report any failure on the job
        return _notify(_fail(job, exc, "Job"))


def run_render(job: Job, spans: list[ClipSpan] | None) -> Job:
    with logs.job_context(job.id), slots.job_slot(job):
        return _run_render(job, spans)


def _run_render(job: Job, spans: list[ClipSpan] | None) -> Job:
    try:
        return _notify(render(job, spans))
    except Exception as exc:  # noqa: BLE001
        return _notify(_fail(job, exc, "Render"))


def save_upload(job: Job, fileobj, filename: str) -> Path:
    """Store an uploaded file as the job's source.mp4 (remuxed to mp4 if needed)."""
    d = store.job_dir(job.id)
    raw = d / ("upload" + Path(filename).suffix.lower())
    try:
        with raw.open("wb") as fh:
            shutil.copyfileobj(fileobj, fh, 1024 * 1024)
    except BaseException:
        raw.unlink(missing_ok=True)
        raise
    if raw.suffix == ".mp4":
        raw.rename(_source_path(job))
    else:
        try:
            to_mp4(raw, _source_path(job))
        finally:
            raw.unlink(missing_ok=True)
    return _source_path(job)


def to_mp4(raw: Path, out: Path) -> None:
    """Rewrap ``raw`` as MP4 without re-encoding when its codecs allow (most .mov / .mkv); encode otherwise.

    Every clip is encoded once when it is rendered, so encoding the whole upload first only cost time and quality.
    """
    from app.services import proc

    copied = proc.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-map", "0:v:0", "-map", "0:a:0?",
                       "-c", "copy", str(out)], capture_output=True)
    if copied.returncode == 0 and out.exists() and out.stat().st_size > 0:
        return
    out.unlink(missing_ok=True)
    log.info("%s cannot be rewrapped as MP4, encoding it", raw.name)
    proc.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-c:v", "libx264",
              "-preset", "veryfast", "-c:a", "aac", str(out)], check=True)


__all__ = ["run", "run_render", "analyse", "render", "save_upload", "Clip"]


def _hook(title: str | None, opts) -> str | None:
    if title and opts.caption_script == "roman":
        from app.services.transliterate import romanize

        return romanize(title)
    return title
