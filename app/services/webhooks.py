"""Tell Zapier, Make, n8n or any URL when a job finishes (POST JSON)."""
from __future__ import annotations

import logging

import httpx

from app.core.config import settings

log = logging.getLogger(__name__)


def target(job) -> str | None:
    return job.options.webhook_url or settings.webhook_url


def payload(job, event: str) -> dict:
    base = (settings.public_url or "").rstrip("/")
    clips = [{"index": c.index, "title": c.title, "description": c.description, "hashtags": c.hashtags,
              "start": c.start, "end": c.end, "viral": c.viral, "posts": c.posts,
              "video_url": base + c.video_url if c.video_url else None} for c in job.clips]
    return {"event": event, "job_id": job.id, "title": job.title, "status": job.status.value,
            "error": job.error, "collection": job.collection, "clips": clips}


def notify(job, event: str) -> bool:
    url = target(job)
    if not url:
        return False
    try:
        httpx.post(url, json=payload(job, event), timeout=10).raise_for_status()
        return True
    except httpx.HTTPError as exc:
        log.warning("Webhook to %s failed: %s", httpx.URL(url).host, type(exc).__name__)
        return False
