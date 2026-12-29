"""The usual way: read the whole body back."""

from __future__ import annotations

import tempfile
from typing import IO


def whole_body(file: IO[bytes] | tempfile.SpooledTemporaryFile[bytes]) -> bytes:
    """The whole content, from byte 0; the position is put back afterwards."""
    position = file.tell()
    try:
        file.seek(0)
        return file.read()
    finally:
        file.seek(position)
