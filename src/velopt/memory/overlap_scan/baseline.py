"""The usual way: read everything, decompress everything, then look."""

from __future__ import annotations

import gzip
import zlib
from typing import IO

from velopt.memory.overlap_scan.optimized import ScanError


def contains_marker(source: IO[bytes], marker: bytes, *, compression: str = "none") -> bool:
    if not marker:
        raise ValueError("the marker must not be empty")
    data = source.read()
    try:
        if compression == "gzip":
            data = gzip.decompress(data)
        elif compression != "none":
            data = zlib.decompress(data, 15 if compression == "zlib" else -15)
    except (zlib.error, EOFError, OSError) as error:
        raise ScanError(str(error)) from error
    return marker in data
