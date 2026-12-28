"""The usual way: send the whole file, and after a failure send the whole file again."""

from __future__ import annotations

from collections.abc import Callable
from typing import BinaryIO

from velopt.io.resumable_upload.optimized import UploadTarget


def upload_whole(
    source: BinaryIO,
    size: int,
    start: Callable[[], UploadTarget],
    *,
    part_bytes: int = 1 << 20,
    attempts: int = 5,
) -> None:
    """``start`` gives an empty target for each attempt."""
    for attempt in range(1, attempts + 1):
        target, offset = start(), 0
        source.seek(0)
        try:
            while offset < size:
                offset = target.append(offset, source.read(min(part_bytes, size - offset)))
            return
        except ConnectionError:
            if attempt == attempts:
                raise
