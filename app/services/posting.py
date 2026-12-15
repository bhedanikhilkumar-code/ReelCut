"""Post one rendered clip to a platform. Shared by the Publish buttons, the scheduler and MCP."""
from __future__ import annotations

from collections.abc import Callable
from typing import cast

from app.core import store
from app.core.config import settings


class PostError(RuntimeError):
    pass


def _clip(job, n: int):
    if n < 0 or n >= len(job.clips):
        raise PostError("No such clip")
    path = store.job_dir(job.id) / "clips" / f"clip_{n}.mp4"
    if not path.exists():
        raise PostError("Clip not rendered yet")
    return job.clips[n], path


def youtube(job, n: int, account: str | None = None, privacy: str = "private") -> str:
    from app.services import publisher

    if not publisher.is_authorized(account):
        if publisher.account_slug(account) != publisher.MAIN:
            raise PostError(f"No YouTube account called {account}")
        raise PostError("YouTube is not connected yet")
    clip, path = _clip(job, n)
    res = publisher.upload_short(path, clip.title or job.title, clip.description or "", clip.hashtags,
                                 cast(publisher.Privacy, privacy),
                                 job.options.language, account=account)
    clip.youtube_url = res.url
    return res.url


def instagram(job, n: int, account: str | None = None, **_) -> str:
    from app.services import instagram as ig

    if ig.load_account(account) is None:
        if ig.account_slug(account) != ig.MAIN:
            raise PostError(f"No Instagram account called {account}")
        raise PostError("Instagram is not connected yet")
    clip, path = _clip(job, n)
    public = f"{settings.public_url.rstrip('/')}/jobs/{job.id}/clips/{n}/video" if settings.public_url else None
    caption = (clip.posts or {}).get("instagram") or ig.build_caption(clip.title or job.title, clip.description or "", clip.hashtags)
    clip.instagram_url = ig.publish_reel(path, caption, True, public, account=account)
    return clip.instagram_url


def _social(platform: str):
    def run(job, n: int, account: str | None = None, **_) -> str:
        from app.services import metadata, social

        clip, path = _clip(job, n)
        text = (clip.posts or {}).get(platform)
        if not text:
            text = metadata.template_posts(clip.title or job.title, clip.description or "", clip.hashtags).get(
                platform if platform in metadata.PLATFORMS else "instagram")
        public = f"{settings.public_url.rstrip('/')}/jobs/{job.id}/clips/{n}/video" if settings.public_url else None
        try:
            url = social.post(platform, path, text or clip.title or job.title, account, public)
        except social.SocialError as exc:
            raise PostError(str(exc)) from exc
        clip.social_urls = {**(clip.social_urls or {}), platform: url}
        return url
    return run


PLATFORMS: dict[str, Callable[..., str]] = {"youtube": youtube, "instagram": instagram}
for _p in ("tiktok", "linkedin", "x", "facebook", "threads", "bluesky", "pinterest"):
    PLATFORMS[_p] = _social(_p)


def post(job, n: int, platform: str, account: str | None = None, **kw) -> str:
    fn = PLATFORMS.get(platform)
    if fn is None:
        raise PostError(f"Unknown platform {platform}")
    url = fn(job, n, account, **kw)
    store.update(job)
    return url
