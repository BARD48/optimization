"""The usual way: build the archive in memory, then send it."""

from __future__ import annotations

import io
import os
import zipfile
from collections.abc import Iterable

from velopt.io.streamed_archive.optimized import Source


def zip_whole(members: Iterable[tuple[str, Source]]) -> bytes:
    """Every byte is there before the first one can leave."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, source in members:
            if isinstance(source, str | os.PathLike):
                archive.write(source, name)
            else:
                archive.writestr(name, b"".join(source))
    return buffer.getvalue()
