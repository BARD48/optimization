"""Check for disk space before a large job starts.

A backup or an index build that fills the disk fails near its end, and until then it has taken the
space away from everything else on that disk. Its size is seldom a surprise: it is about that of the
last run. So ask first, on the disk that will be written to, and leave a reserve for the others.
"""

from __future__ import annotations

import errno
import math
import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


class NotEnoughSpace(OSError):
    """An ``OSError`` with ``errno.ENOSPC``, like the one the job would have met on its way."""

    def __init__(self, needed: int, free: int, path: str) -> None:
        super().__init__(errno.ENOSPC, f"{_size(needed)} needed, {_size(free)} free", path)
        self.needed = needed
        self.free = free


@dataclass(frozen=True)
class Room:
    """What was asked for and what is there, in bytes, for a log line."""

    needed: int
    free: int


def require_space(
    path: str | os.PathLike[str],
    *,
    last_size: int | None = None,
    factor: float = 1.2,
    floor: int = 1024**3,
    usage: Callable[[str], Any] = shutil.disk_usage,
) -> Room:
    """Raise :class:`NotEnoughSpace` unless a job that writes to ``path`` will have enough room.

    Needed are ``last_size * factor`` bytes for the job, where ``last_size`` is the size of the
    result last time, and ``floor`` bytes that must stay free for everything else. Without a
    ``last_size`` only the floor is required. If the old result stays until the new one is
    complete, that is already right, since the old one is not counted as free.

    ``path`` need not exist yet: the nearest folder above it that does is asked, after following
    links, so it is the right disk. ``FileNotFoundError`` if there is none, such as a drive that
    is not connected. ``usage`` gets that folder and returns an object with ``free``.

    The answer holds for this moment. Nothing is reserved. Safe for threads.
    """
    if last_size is not None and last_size < 0:
        raise ValueError("last_size must not be negative")
    if factor <= 0 or floor < 0:
        raise ValueError("factor must be positive and floor not negative")
    place = os.path.realpath(path)
    while not os.path.exists(place):
        above = os.path.dirname(place)
        if above == place:
            raise FileNotFoundError(errno.ENOENT, "there is no such disk", os.fspath(path))
        place = above
    needed = math.ceil((last_size or 0) * factor) + floor
    free = usage(place).free
    if free < needed:
        raise NotEnoughSpace(needed, free, os.fspath(path))
    return Room(needed, free)


def _size(count: int) -> str:
    amount = float(count)
    for unit in ("B", "KiB", "MiB", "GiB"):
        if amount < 1024:
            return f"{amount:.0f} {unit}" if unit == "B" else f"{amount:.1f} {unit}"
        amount /= 1024
    return f"{amount:.1f} TiB"
