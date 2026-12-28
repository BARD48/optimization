"""The usual way: convert at every step, to be on the safe side."""

from __future__ import annotations

from PIL import Image


def ensure_mode(image: Image.Image, mode: str) -> Image.Image:
    """Always convert. If the mode is right already, this is a copy of every pixel."""
    return image.convert(mode)
