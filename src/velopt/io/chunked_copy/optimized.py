"""Store a stream in a file block by block: hashed, counted and limited in one pass.

Reading an upload whole, only to learn its size and digest before writing it down, holds all of it
in memory, and a size check made afterwards comes too late. Here every block is counted before it
is kept, and the target appears only when everything is well.
"""

from __future__ import annotations

import hashlib
import os
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


class Readable(Protocol):
    def read(self, size: int, /) -> bytes | None: ...


class StreamTooLarge(ValueError):
    """The source holds more than ``limit`` bytes. Nothing was kept."""

    def __init__(self, limit: int) -> None:
        super().__init__(f"the stream is longer than {limit} bytes")
        self.limit = limit


@dataclass(frozen=True)
class CopyResult:
    size: int
    digest: str


def copy_stream(
    source: Readable,
    target: str | os.PathLike[str],
    *,
    limit: int,
    block: int = 1 << 18,
    algorithm: str = "sha256",
) -> CopyResult:
    """Copy ``source`` to the file ``target``; return its size and hexadecimal digest.

    The source is read to its end, never more than one byte past ``limit``. It may return fewer
    bytes than asked for. The bytes go to a hidden file next to ``target``, which is renamed over
    it at the end: on any error or interruption that file is removed and an existing target stays
    as it was.

    Raises :class:`StreamTooLarge` past the limit, :class:`BlockingIOError` when a non-blocking
    source has nothing to give yet, and whatever the source or the disk raises. Threads may copy
    at the same time, each from a source of its own.
    """
    if limit < 0 or block < 1:
        raise ValueError("limit must not be negative and block must be at least 1")
    digest = hashlib.new(algorithm)
    final = Path(target)
    partial = final.with_name(f".{secrets.token_hex(8)}.part")
    size = 0
    try:
        with open(partial, "xb") as output:
            while True:
                piece = source.read(min(block, limit - size + 1))
                if piece is None:
                    raise BlockingIOError("the source is non-blocking and has no data yet")
                if not piece:
                    break
                size += len(piece)
                if size > limit:
                    raise StreamTooLarge(limit)
                digest.update(piece)
                output.write(piece)
        os.replace(partial, final)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    return CopyResult(size, digest.hexdigest())
