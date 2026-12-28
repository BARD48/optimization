"""The usual way: read everything, then look at it, hash it and write it."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import BinaryIO

from velopt.io.chunked_copy.optimized import CopyResult, StreamTooLarge


def copy_stream(
    source: BinaryIO, target: str | os.PathLike[str], *, limit: int, algorithm: str = "sha256"
) -> CopyResult:
    """The whole stream is in memory before its size is known."""
    data = source.read()
    if len(data) > limit:
        raise StreamTooLarge(limit)
    Path(target).write_bytes(data)
    return CopyResult(len(data), hashlib.new(algorithm, data).hexdigest())
