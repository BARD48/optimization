"""The usual way: a hash of the file as it is."""

from __future__ import annotations

import hashlib


def pixel_key(data: bytes) -> str:
    """No decoding, but the same picture saved by another encoder gets another key."""
    return hashlib.sha256(data).hexdigest()
