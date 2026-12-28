"""A key for "the same picture", whatever encoder, level or format wrote the file.

A hash of the file changes when the same pixels are saved again with other settings, and a cache
keyed by it then misses. This key hashes what the file decodes to. That costs a full decode for
every look-up, which is often more than the cache saves.
"""

from __future__ import annotations

import hashlib
import io

from PIL import Image


def pixel_key(data: bytes) -> str:
    """Return a hex SHA-256 over size, mode and pixels of an encoded image.

    Equal for all lossless files of one picture, different for different pixels, sizes or modes.
    Palette images, and images with a transparent colour, are compared by the colours they show,
    because the order of a palette is the encoder's own business. Metadata does not count: neither
    resolution, colour profile nor a rotation note.

    Raises the library's ``OSError`` for data that does not decode. Keeps no state, so any number
    of threads may call it.
    """
    with Image.open(io.BytesIO(data)) as image:
        image.load()
        shown: Image.Image = image
        if image.mode == "P" or "transparency" in image.info:
            shown = image.convert("RGBA" if "transparency" in image.info else "RGB")
        digest = hashlib.sha256(f"{shown.mode} {shown.width} {shown.height}\n".encode())
        digest.update(shown.tobytes())
    return digest.hexdigest()
