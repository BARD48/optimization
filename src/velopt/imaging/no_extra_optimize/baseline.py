"""The usual way: switch on ``optimize``, because it sounds like something one always wants."""

from __future__ import annotations

import io

from PIL import Image


def save_png(image: Image.Image) -> bytes:
    """Let the encoder search for the smallest file it can write, on every page."""
    output = io.BytesIO()
    image.save(output, "PNG", optimize=True)
    return output.getvalue()
