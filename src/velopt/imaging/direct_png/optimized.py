"""A PNG encoder for 8 bit pixels that are already in memory.

A renderer hands over rows of bytes. A PNG is those rows, each with one filter byte in front,
compressed by zlib and wrapped in chunks. Nothing in that needs an image object, a second copy of
the pixels, or five trial filters a row, so this module does only what the format asks for.
"""

from __future__ import annotations

import struct
import zlib
from collections.abc import Iterator

SIGNATURE = b"\x89PNG\r\n\x1a\n"
#: mode -> (bytes per pixel, colour type of the PNG header)
MODES = {"L": (1, 0), "RGB": (3, 2), "LA": (2, 4), "RGBA": (4, 6)}
FILTERS = {"none": 0, "up": 2}

_LARGEST_SIDE = 2**31 - 1
_BLOCK = 1 << 18


class PngError(ValueError):
    """The pixels, their size or an option do not describe an image this encoder can write."""


def _chunk(name: bytes, data: bytes) -> bytes:
    """Length, name, data and a checksum over name and data; both numbers in network order."""
    checksum = zlib.crc32(data, zlib.crc32(name))
    return b"".join((len(data).to_bytes(4, "big"), name, data, checksum.to_bytes(4, "big")))


def _plain_rows(
    view: memoryview, row: int, stride: int, height: int
) -> Iterator[bytes | memoryview]:
    for start in range(0, height * stride, stride):
        yield b"\0"
        yield view[start : start + row]


def _up_rows(view: memoryview, row: int, stride: int, height: int) -> Iterator[bytes]:
    """Each byte minus the byte above it, modulo 256, a whole row in one big integer.

    The high bit of every byte is kept out of the subtraction, so no byte borrows from its
    neighbour, and is put right afterwards.
    """
    high = int.from_bytes(b"\x80" * row, "little")
    low = high ^ int.from_bytes(b"\xff" * row, "little")
    above = 0
    for start in range(0, height * stride, stride):
        here = int.from_bytes(view[start : start + row], "little")
        difference = ((here | high) - (above & low)) ^ ((here ^ above ^ high) & high)
        yield b"\2"
        yield difference.to_bytes(row, "little")
        above = here


def encode_png(
    pixels: bytes | bytearray | memoryview,
    width: int,
    height: int,
    mode: str = "RGB",
    *,
    stride: int | None = None,
    level: int = 1,
    row_filter: str = "none",
    max_pixels: int = 200_000_000,
) -> bytes:
    """Return the PNG file of a raw 8 bit image.

    ``pixels`` holds ``height`` rows of ``stride`` bytes, top row first; a row's bytes after its
    ``width`` pixels are padding and are left out. The last row may come without its padding.
    ``row_filter="up"`` stores differences between rows: smaller for photographs and gradients,
    a little slower. ``level`` is zlib's; at low levels the work this encoder leaves out is a large
    part of the whole. No metadata is written: no resolution, colour profile or text.

    Raises :class:`PngError` when the buffer's length, the size or an option is wrong.
    """
    if mode not in MODES:
        raise PngError(f"mode must be one of {', '.join(MODES)}, not {mode!r}")
    if row_filter not in FILTERS:
        raise PngError(f"row_filter must be one of {', '.join(FILTERS)}, not {row_filter!r}")
    if not -1 <= level <= 9:
        raise PngError("level must be between -1 and 9")
    if not (1 <= width <= _LARGEST_SIDE and 1 <= height <= _LARGEST_SIDE):
        raise PngError(f"a PNG cannot be {width} x {height}")
    if width * height > max_pixels:
        raise PngError(f"{width} x {height} is more than max_pixels ({max_pixels})")
    channels, colour = MODES[mode]
    row = width * channels
    stride = row if stride is None else stride
    if stride < row:
        raise PngError(f"a row needs {row} bytes, the stride is {stride}")
    try:
        view = memoryview(pixels).cast("B")
    except TypeError as error:
        raise PngError(f"pixels must be one contiguous buffer: {error}") from None
    shortest = stride * (height - 1) + row
    if not shortest <= len(view) <= stride * height:
        raise PngError(f"expected {shortest} to {stride * height} bytes, got {len(view)}")

    parts = [
        SIGNATURE,
        _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, colour, 0, 0, 0)),
    ]
    squeeze = zlib.compressobj(level)
    rows = (_up_rows if row_filter == "up" else _plain_rows)(view, row, stride, height)
    waiting: list[bytes] = []
    size = 0
    for piece in rows:
        body = squeeze.compress(piece)
        if body:
            waiting.append(body)
            size += len(body)
            if size >= _BLOCK:
                parts.append(_chunk(b"IDAT", b"".join(waiting)))
                waiting, size = [], 0
    waiting.append(squeeze.flush())
    parts.append(_chunk(b"IDAT", b"".join(waiting)))
    parts.append(_chunk(b"IEND", b""))
    return b"".join(parts)
