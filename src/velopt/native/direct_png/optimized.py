"""A PNG encoder for 8 bit pixels in memory, in one call of compiled code where that is installed.

Python checks the description of the image, so errors are the same everywhere. Compiled code then
adds the filter bytes, compresses, and writes the chunks while other Python threads go on. Without
it, Python's ``zlib`` does the same work row by row.
"""

from __future__ import annotations

import struct
import sys
import zlib
from collections.abc import Iterator

try:
    from velopt import _native
except ImportError:  # the extension is optional
    _native = None  # type: ignore[assignment]

SIGNATURE = b"\x89PNG\r\n\x1a\n"
#: mode -> (bytes per pixel, colour type of the PNG header)
MODES = {"L": (1, 0), "RGB": (3, 2), "LA": (2, 4), "RGBA": (4, 6)}
FILTERS = {"none": 0, "up": 2}

_LARGEST_SIDE = 2**31 - 1
_BLOCK = 1 << 18


class PngError(ValueError):
    """The pixels, their size or an option do not describe an image this encoder can write."""


def encode_png_native(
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

    Arguments and errors are those of ``velopt.imaging.encode_png``. ``pixels`` holds ``height``
    rows of ``stride`` bytes, top row first; bytes after the ``width`` pixels of a row are left out,
    and the last row may come without them. ``level`` is -1 to 9, ``row_filter`` is ``"none"`` or
    ``"up"``. No metadata is written.

    The file shows the same pixels with and without the extension, but its bytes differ: the two
    use different compressors, and each makes its own choices. Do not compare or hash the files of
    different machines; compare the pixels.

    Raises :class:`PngError` when the buffer's length, the size or an option is wrong.

    Thread-safe. The compiled code reads ``bytes``, and views of ``bytes``, in place without the
    interpreter lock. Any other buffer could be written to meanwhile, so it is copied first.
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

    if _native is not None:
        step, up = min(stride, sys.maxsize), row_filter == "up"
        # -1 means "the usual level", which is 6 in every zlib.
        depth = 6 if level == -1 else level
        file = _native.encode_png(view, width, height, channels, step, depth, up)
        if file is not None:
            return file
    header = struct.pack(">IIBBBBB", width, height, 8, colour, 0, 0, 0)
    rows = (_up_rows if row_filter == "up" else _plain_rows)(view, row, stride, height)
    return b"".join((SIGNATURE, _chunk(b"IHDR", header), *_data(rows, level), _chunk(b"IEND", b"")))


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


def _data(rows: Iterator[bytes | memoryview], level: int) -> Iterator[bytes]:
    """The compressed rows, cut into ``IDAT`` chunks."""
    squeeze = zlib.compressobj(level)
    waiting = bytearray()
    for piece in rows:
        waiting += squeeze.compress(piece)
        if len(waiting) >= _BLOCK:
            yield _chunk(b"IDAT", bytes(waiting))
            waiting.clear()
    yield _chunk(b"IDAT", bytes(waiting) + squeeze.flush())
