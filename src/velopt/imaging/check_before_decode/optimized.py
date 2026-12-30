"""Read width and height of a PNG, JPEG or GIF from its header bytes.

A file of a few kilobytes can decode to gigabytes of pixels. Its size is written in the first bytes
(PNG), in a marker segment (JPEG) or in small blocks between the data (GIF), so an image that is
too large can be refused without decoding a single pixel.
"""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass


class ImageHeaderError(ValueError):
    """The bytes are not a PNG, JPEG or GIF, or their header is damaged or cut off."""


class ImageTooLarge(ValueError):
    """The header is fine and announces more than the caller allows."""


@dataclass(frozen=True)
class ImageInfo:
    format: str
    width: int
    height: int

    @property
    def pixels(self) -> int:
        return self.width * self.height


def _png(data: memoryview) -> tuple[int, int]:
    if len(data) < 33:
        raise ImageHeaderError("PNG header cut off")
    length, kind, width, height = struct.unpack_from(">I4sII", data, 8)
    if length != 13 or kind != b"IHDR":
        raise ImageHeaderError("PNG does not begin with its header chunk")
    if zlib.crc32(data[12:29]) != struct.unpack_from(">I", data, 29)[0]:
        raise ImageHeaderError("PNG header has a wrong checksum")
    return width, height


def _jpeg(data: memoryview) -> tuple[int, int]:
    """Walk the marker segments up to the pixel data; exactly one of them states the size."""
    size: tuple[int, int] | None = None
    at = 2
    while True:
        if at >= len(data):
            raise ImageHeaderError("JPEG cut off before its pixel data")
        if data[at] != 0xFF:
            raise ImageHeaderError("JPEG has no marker where one must be")
        while at < len(data) and data[at] == 0xFF:  # a marker may be preceded by fill bytes
            at += 1
        if at >= len(data):
            raise ImageHeaderError("JPEG cut off inside a marker")
        marker = data[at]
        at += 1
        if marker == 0x01 or 0xD0 <= marker <= 0xD7:  # markers without a segment
            continue
        if marker in (0x00, 0xD8, 0xD9):
            raise ImageHeaderError("JPEG has a misplaced marker")
        if marker == 0xDA:  # the pixel data begins
            if size is None:
                raise ImageHeaderError("JPEG pixel data without a frame header")
            return size
        if at + 2 > len(data):
            raise ImageHeaderError("JPEG cut off inside a segment")
        (length,) = struct.unpack_from(">H", data, at)
        if length < 2 or at + length > len(data):
            raise ImageHeaderError("JPEG segment has a wrong length or is cut off")
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            if size is not None:
                raise ImageHeaderError("JPEG states its size twice")
            if length < 8:
                raise ImageHeaderError("JPEG frame header is too short")
            height, width = struct.unpack_from(">HH", data, at + 3)
            size = width, height
        at += length


def _gif(data: memoryview) -> tuple[int, int]:
    """The canvas, enlarged by any frame that reaches beyond it, as decoders enlarge it too."""
    if len(data) < 13:
        raise ImageHeaderError("GIF header cut off")
    width, height, flags = struct.unpack_from("<HHB", data, 6)
    at = 13 + (3 << (flags & 7) + 1 if flags & 0x80 else 0)
    frames = 0
    while at < len(data) and data[at] != 0x3B:
        if data[at] == 0x21:  # an extension: a label, then sub-blocks
            at += 2
        elif data[at] == 0x2C:
            if at + 10 > len(data):
                break
            left, top, wide, high, flags = struct.unpack_from("<HHHHB", data, at + 1)
            width, height = max(width, left + wide), max(height, top + high)
            frames += 1
            at += 11 + (3 << (flags & 7) + 1 if flags & 0x80 else 0)
        else:
            raise ImageHeaderError("GIF has an unknown block")
        while at < len(data) and data[at]:
            at += 1 + data[at]
        at += 1
    if not frames:
        raise ImageHeaderError("GIF cut off before its first frame, or without one")
    return width, height


def image_size(data: bytes | bytearray | memoryview) -> ImageInfo:
    """Return format, width and height of an encoded image without decoding it.

    The beginning of a file is enough if it holds the header; for a JPEG that is everything before
    the pixel data. Raises :class:`ImageHeaderError` for other formats, for a damaged or cut off
    header, and for a side of zero (a JPEG may announce its height later; that is refused too).
    """
    view = memoryview(data).cast("B")
    start = bytes(view[:8])
    if start == b"\x89PNG\r\n\x1a\n":
        name, (width, height) = "PNG", _png(view)
    elif start[:3] == b"\xff\xd8\xff":
        name, (width, height) = "JPEG", _jpeg(view)
    elif start[:6] in (b"GIF87a", b"GIF89a"):
        name, (width, height) = "GIF", _gif(view)
    else:
        raise ImageHeaderError("not a PNG, JPEG or GIF")
    if not (0 < width < 2**31 and 0 < height < 2**31):
        raise ImageHeaderError(f"{name} announces {width} x {height}")
    return ImageInfo(name, width, height)


def check_image(
    data: bytes | bytearray | memoryview, *, max_pixels: int, max_side: int | None = None
) -> ImageInfo:
    """Return the image's size, or raise :class:`ImageTooLarge` if it is above a limit.

    A size equal to a limit is allowed. ``max_side`` also stops very long, thin images. Errors in
    the header are raised as in :func:`image_size`. Both errors are ``ValueError``. The functions
    keep no state, so any number of threads may call them.
    """
    if max_pixels < 1 or (max_side is not None and max_side < 1):
        raise ValueError("limits must be at least 1")
    info = image_size(data)
    if info.pixels > max_pixels:
        raise ImageTooLarge(f"{info.width} x {info.height} is more than {max_pixels} pixels")
    if max_side is not None and max(info.width, info.height) > max_side:
        raise ImageTooLarge(f"{info.width} x {info.height} has a side above {max_side}")
    return info
