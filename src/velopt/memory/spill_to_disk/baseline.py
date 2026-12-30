"""The usual way: collect everything in memory, however much it turns out to be."""

from __future__ import annotations

import io
from collections.abc import Iterable


def collect(chunks: Iterable[bytes]) -> io.BytesIO:
    """Return a file with all chunks, positioned at its start."""
    memory = io.BytesIO()
    for chunk in chunks:
        memory.write(chunk)
    memory.seek(0)
    return memory
