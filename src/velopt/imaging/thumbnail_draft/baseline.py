"""The usual way: decode every pixel, then shrink the picture."""

from __future__ import annotations

import io

from PIL import Image


def decode_reduced(data: bytes, longest: int) -> Image.Image:
    """A full decode, whatever the size of the preview."""
    with Image.open(io.BytesIO(data)) as image:
        image.load()
        scale = min(1.0, longest / max(image.size))
        width, height = (max(1, round(side * scale)) for side in image.size)
        return image.resize((width, height), Image.Resampling.LANCZOS)
