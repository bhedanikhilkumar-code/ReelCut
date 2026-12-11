"""One background thread while the server runs: due scheduled posts and channel checks."""
from __future__ import annotations

import logging
import threading
import time

log = logging.getLogger(__name__)
_started = False


def _start_job(job) -> None:
    from app import pipeline

    threading.Thread(target=pipeline.run, args=(job,), daemon=True).start()


def tick() -> None:
    from app.services import scheduler, watcher

    for fn in (scheduler.run_due, lambda: watcher.run_due(_start_job)):
        try:
            fn()
        except Exception:  # noqa: BLE001
            log.exception("Background task failed")


def start(interval: float = 30.0) -> None:
    global _started
    if _started:
        return
    _started = True

    def loop():
        while True:
            time.sleep(interval)
            tick()

    threading.Thread(target=loop, name="reelcut-background", daemon=True).start()
