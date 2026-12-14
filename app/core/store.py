"""Very small job store: in memory, mirrored to storage/<id>/job.json."""
from __future__ import annotations

import re
import threading
import uuid
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.core.models import Job, JobOptions

_lock = threading.Lock()
_jobs: dict[str, Job] = {}
# Job ids are 12 hex characters; anything else (``..``, slashes) must never become a path.
SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def is_safe_id(job_id: str) -> bool:
    return bool(SAFE_ID.match(job_id or ""))


def job_dir(job_id: str) -> Path:
    if not is_safe_id(job_id):
        raise ValueError(f"Invalid job id {job_id!r}")
    d = settings.storage_dir / job_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def create(source: str, options: JobOptions) -> Job:
    job = Job(id=uuid.uuid4().hex[:12], source=source, options=options)
    save(job)
    return job


def save(job: Job) -> None:
    with _lock:
        _jobs[job.id] = job
        (job_dir(job.id) / "job.json").write_text(job.model_dump_json(indent=2), encoding="utf-8")


def get(job_id: str) -> Job | None:
    if not is_safe_id(job_id):
        return None
    with _lock:
        if job_id in _jobs:
            return _jobs[job_id]
    path = settings.storage_dir / job_id / "job.json"
    if path.exists():
        job = Job.model_validate_json(path.read_text(encoding="utf-8"))
        _jobs[job_id] = job
        return job
    return None


def forget(job_id: str) -> None:
    """Drop a job from the in-memory cache (its folder is the caller's to remove)."""
    with _lock:
        _jobs.pop(job_id, None)


def update(job: Job, **fields: Any) -> Job:
    for k, v in fields.items():
        setattr(job, k, v)
    save(job)
    return job


def recent(limit: int = 10) -> list[Job]:
    """Newest jobs first, read from disk so they survive restarts."""
    if not settings.storage_dir.exists():
        return []
    files = sorted(settings.storage_dir.glob("*/job.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    jobs = []
    for f in files[:limit]:
        job = get(f.parent.name)
        if job is not None:
            jobs.append(job)
    return jobs


ACTIVE = {"queued", "downloading", "transcribing", "selecting", "rendering"}


def recover_interrupted() -> int:
    """Mark jobs that were running when ReelCut last stopped as failed, so they do not spin forever.

    Called once at startup, before any new job can start. Returns how many were fixed.
    """
    from app.core.models import JobStatus

    fixed = 0
    if not settings.storage_dir.exists():
        return 0
    for f in settings.storage_dir.glob("*/job.json"):
        try:
            job = get(f.parent.name)
        except ValueError:  # unreadable job.json: leave it alone
            continue
        if job is not None and job.status.value in ACTIVE:
            update(job, status=JobStatus.failed, message="Failed",
                   error="Stopped because ReelCut was closed while this job was running. Start it again.")
            fixed += 1
    return fixed
