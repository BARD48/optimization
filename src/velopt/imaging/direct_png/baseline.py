"""The usual way: wrap the pixels in an image object and let the library save it."""

from __future__ import annotations

import io

from PIL import Image


def encode_png(
    pixels: bytes | bytearray | memoryview,
    width: int,
    height: int,
    mode: str = "RGB",
    *,
    stride: int | None = None,
    level: int = 1,
) -> bytes:
    """Encode with Pillow. It copies the pixels and tries all five filters on every row."""
    image = Image.frombytes(mode, (width, height), bytes(pixels), "raw", mode, stride or 0)
    output = io.BytesIO()
    image.save(output, "PNG", compress_level=level)
    return output.getvalue()
