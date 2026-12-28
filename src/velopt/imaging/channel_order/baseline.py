"""The usual ways: through an image object, or with a loop over the pixels."""

from __future__ import annotations

from PIL import Image


def swap_red_blue(
    pixels: bytes, width: int, height: int, channels: int = 3, *, stride: int | None = None
) -> bytes:
    """Read the bytes as BGR into an image, and take them out again as RGB. Drops padding."""
    target, source = {3: ("RGB", "BGR"), 4: ("RGBA", "BGRA")}[channels]
    image = Image.frombuffer(target, (width, height), pixels, "raw", source, stride or 0, 1)
    return image.tobytes()


def swap_per_pixel(
    pixels: bytes, width: int, height: int, channels: int = 3, *, stride: int | None = None
) -> bytearray:
    """Exchange two bytes per pixel in a Python loop. Keeps padding."""
    out = bytearray(pixels)
    row = width * channels
    for start in range(0, height * (stride or row), stride or row):
        for at in range(start, start + row, channels):
            out[at], out[at + 2] = out[at + 2], out[at]
    return out
