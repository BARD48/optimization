"""The usual way: decode the image, then look at how large it is."""

from __future__ import annotations

import io

from PIL import Image

from velopt.imaging.check_before_decode.optimized import ImageInfo, ImageTooLarge


def check_image(data: bytes, *, max_pixels: int) -> ImageInfo:
    """By the time the size is compared, every pixel has been decoded into memory."""
    with Image.open(io.BytesIO(data)) as image:
        image.load()
        info = ImageInfo(image.format or "", *image.size)
    if info.pixels > max_pixels:
        raise ImageTooLarge(f"{info.width} x {info.height} is more than {max_pixels} pixels")
    return info


def check_opened(data: bytes, *, max_pixels: int) -> ImageInfo:
    """The better way with Pillow: ``open`` reads the header only, so compare before ``load``."""
    with Image.open(io.BytesIO(data)) as image:
        info = ImageInfo(image.format or "", *image.size)
    if info.pixels > max_pixels:
        raise ImageTooLarge(f"{info.width} x {info.height} is more than {max_pixels} pixels")
    return info
