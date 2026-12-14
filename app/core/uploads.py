"""Copy uploaded files to disk with a size cap, removing partial files on failure."""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import BinaryIO

CHUNK = 1024 * 1024


class UploadTooLarge(ValueError):
    """Raised when an upload is bigger than the allowed size."""

    def __init__(self, limit_mb: int):
        super().__init__(f"File is too large (limit {limit_mb} MB)")
        self.limit_mb = limit_mb


class LimitedReader:
    """File-like wrapper that raises :class:`UploadTooLarge` past ``limit_mb`` (0 = no limit)."""

    def __init__(self, fileobj: BinaryIO, limit_mb: int):
        self._f = fileobj
        self._limit = limit_mb * 1024 * 1024
        self._mb = limit_mb
        self.read_bytes = 0

    def read(self, size: int = -1) -> bytes:
        data = self._f.read(size)
        self.read_bytes += len(data)
        if self._limit and self.read_bytes > self._limit:
            raise UploadTooLarge(self._mb)
        return data


def save(fileobj: BinaryIO, dest: Path, limit_mb: int) -> Path:
    """Write ``fileobj`` to ``dest``; on any error (including too large) remove the partial file."""
    try:
        with dest.open("wb") as fh:
            shutil.copyfileobj(LimitedReader(fileobj, limit_mb), fh, CHUNK)
    except BaseException:
        dest.unlink(missing_ok=True)
        raise
    return dest
