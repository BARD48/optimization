"""The usual way: the item changed when its bytes did."""

from __future__ import annotations

import hashlib


def raw_changed(raw: bytes, previous: str | None) -> tuple[bool, str]:
    """Returns whether to process the item, and the digest to store."""
    digest = hashlib.blake2b(raw, digest_size=16).hexdigest()
    return digest != previous, digest
