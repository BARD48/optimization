"""The usual way in pure Python: Python's zlib, fed with one row after the other."""

from __future__ import annotations

import struct
import zlib

COLOURS = {"L": (1, 0), "RGB": (3, 2), "LA": (2, 4), "RGBA": (4, 6)}


def _chunk(name: bytes, data: bytes) -> bytes:
    """Length, name, data and a checksum over name and data; both numbers in network order."""
    checksum = zlib.crc32(data, zlib.crc32(name))
    return b"".join((len(data).to_bytes(4, "big"), name, data, checksum.to_bytes(4, "big")))


def encode_png(
    pixels: bytes | bytearray | memoryview,
    width: int,
    height: int,
    mode: str = "RGB",
    *,
    stride: int | None = None,
    level: int = 1,
    row_filter: str = "none",
) -> bytes:
    """Return the PNG file of a raw 8 bit image that is known to be described correctly."""
    channels, colour = COLOURS[mode]
    row = width * channels
    stride = stride or row
    squeeze, body = zlib.compressobj(level), []
    above = bytes(row)
    for start in range(0, height * stride, stride):
        here = bytes(pixels[start : start + row])
        if row_filter == "up":
            line = b"\2" + bytes((a - b) & 255 for a, b in zip(here, above, strict=True))
        else:
            line = b"\0" + here
        body.append(squeeze.compress(line))
        above = here
    body.append(squeeze.flush())
    header = struct.pack(">IIBBBBB", width, height, 8, colour, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", b"".join(body))
        + _chunk(b"IEND", b"")
    )
