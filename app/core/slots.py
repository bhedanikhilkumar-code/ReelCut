"""Cap how many jobs analyse or render at once (``REELCUT_MAX_JOBS``; 0 = no cap, the default).

Each job holds one slot while it runs; the rest wait in line with a "Waiting" message instead of all fighting
for the CPU, Whisper and FFmpeg at the same time.
"""
from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager

from app.core import store
from app.core.config import settings
from app.core.models import Job

WAITING = "Waiting for another job to finish"

_lock = threading.Lock()
_sem: threading.BoundedSemaphore | None = None
_size = 0


def _semaphore() -> threading.BoundedSemaphore | None:
    global _sem, _size
    n = settings.max_jobs
    if n <= 0:
        return None
    with _lock:
        if _sem is None or _size != n:  # the setting changed: new jobs use the new cap
            _sem, _size = threading.BoundedSemaphore(n), n
        return _sem


@contextmanager
def job_slot(job: Job) -> Iterator[None]:
    """Hold one of ``max_jobs`` slots while the block runs; waits (and says so on the job) when all are taken."""
    sem = _semaphore()
    if sem is None:
        yield
        return
    if not sem.acquire(blocking=False):
        store.update(job, message=WAITING)
        sem.acquire()
    try:
        yield
    finally:
        sem.release()
