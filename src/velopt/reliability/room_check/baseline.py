"""The usual way: start, and clean up when the disk turns out to be too small."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path


def write_and_hope(path: Path, pieces: Iterable[bytes], write: Callable[[int, bytes], int]) -> int:
    """Write all pieces with ``write`` (such as ``os.write``) and return their size in bytes."""
    size = 0
    try:
        with open(path, "wb", buffering=0) as file:
            for piece in pieces:
                size += write(file.fileno(), piece)
    except OSError:
        path.unlink(missing_ok=True)
        raise
    return size
