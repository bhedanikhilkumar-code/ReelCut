"""Command line: python -m app.cli <youtube-url-or-file> [options]."""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from app import pipeline
from app.core import store
from app.core.models import JobOptions, JobStatus
from app.services import publisher
from app.services.downloader import is_playlist_url, is_supported_url, list_playlist


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="reelcut", description="Turn a long video into vertical Shorts.")
    p.add_argument("source", help="YouTube URL or path to a local video")
    p.add_argument("-n", "--clips", type=int, default=3)
    p.add_argument("-l", "--language", default="auto", choices=["auto", "hi", "gu", "en"])
    p.add_argument("--min", dest="min_len", type=float, default=20)
    p.add_argument("--max", dest="max_len", type=float, default=60)
    p.add_argument("-a", "--aspect", default="9:16", choices=["9:16", "4:5", "1:1", "16:9"])
    p.add_argument("--layout", default="auto", choices=["auto", "card", "crop", "split", "track", "motion", "square"])
    p.add_argument("-c", "--captions", dest="caption_style", default="karaoke",
                   choices=["karaoke", "boxed", "minimal", "hormozi", "beast", "pop", "neon", "single", "none"])
    p.add_argument("--position", dest="caption_position", default="bottom", choices=["bottom", "middle", "top"])
    p.add_argument("--no-title", dest="hook_title", action="store_false")
    p.add_argument("--music", type=Path, help="background music file (auto-ducked under speech)")
    p.add_argument("--music-volume", type=float, default=0.12)
    p.add_argument("--max-videos", type=int, default=5, help="videos to take from a playlist")
    p.add_argument("--publish", choices=["private", "unlisted", "public"],
                   help="upload each clip to YouTube Shorts with this privacy")
    p.add_argument("-o", "--out", type=Path, default=Path("out"), help="folder for finished clips")
    return p


def auth_youtube(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="reelcut auth-youtube")
    p.add_argument("--client-secrets", type=Path, required=True)
    args = p.parse_args(argv)
    path = publisher.authorize(args.client_secrets)
    print(f"YouTube connected. Token saved to {path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from app.core import logs

    logs.setup()
    if argv and argv[0] == "auth-youtube":
        return auth_youtube(argv[1:])
    args = build_parser().parse_args(argv)
    if is_playlist_url(args.source):
        videos = list_playlist(args.source, args.max_videos)
        print(f"Playlist: {len(videos)} videos")
        failed = 0
        base_out = args.out
        for i, v in enumerate(videos, start=1):
            print(f"[{i}/{len(videos)}] {v['title']}")
            args.source, args.out = v["url"], base_out / f"video_{i:02d}"
            failed += process(args) != 0
        return 1 if failed == len(videos) else 0
    return process(args)


def process(args: argparse.Namespace) -> int:
    fields = {k: v for k, v in vars(args).items() if k in JobOptions.model_fields}
    if args.music:
        shutil.copy(args.music, pipeline.music_dir() / args.music.name)
        fields["music"] = args.music.name
    opts = JobOptions(**fields)

    local = Path(args.source)
    if local.exists():
        job = store.create(f"upload:{local.name}", opts)
        with local.open("rb") as fh:
            pipeline.save_upload(job, fh, local.name)
    elif is_supported_url(args.source):
        job = store.create(args.source, opts)
    else:
        print(f"Not a file or video link: {args.source}", file=sys.stderr)
        return 2

    print(f"Job {job.id}: working...")
    job = pipeline.run(job)
    if job.status != JobStatus.done:
        print(f"Failed: {job.error}", file=sys.stderr)
        return 1

    args.out.mkdir(parents=True, exist_ok=True)
    clips_dir = store.job_dir(job.id) / "clips"
    for c in job.clips:
        for ext in ("mp4", "srt"):
            shutil.copy(clips_dir / f"clip_{c.index}.{ext}", args.out / f"clip_{c.index + 1}.{ext}")
        print(f"  clip_{c.index + 1}.mp4  {c.start:.1f}-{c.end:.1f}s  {c.title}")
        if args.publish:
            try:
                res = publisher.upload_short(args.out / f"clip_{c.index + 1}.mp4", c.title or "", c.description or "",
                                             c.hashtags, args.publish, job.options.language)
                c.youtube_url = res.url
                print(f"    published: {res.url}")
            except publisher.PublishError as exc:
                print(f"    publish failed: {exc}", file=sys.stderr)
    (args.out / "clips.json").write_text(
        json.dumps([c.model_dump() for c in job.clips], ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Saved {len(job.clips)} clips to {args.out}/ (method: {job.method})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
