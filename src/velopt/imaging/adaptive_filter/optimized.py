"""Decide between two PNG row filters by trying both on a sample.

The "up" filter stores each byte minus the byte above it. In a photograph neighbours resemble each
other, the differences are small and compress well. In a page of text zlib already finds whole
glyphs and blank rows again, and the filter only blurs those repeats. A few rows show which it is.
"""

from __future__ import annotations

import zlib


def _bands(height: int, bands: int, rows: int) -> list[range]:
    """Groups of neighbouring rows, spread evenly; the whole image if it is that small."""
    if bands * rows >= height:
        return [range(height)]
    last = height - rows
    if bands == 1:
        return [range(last // 2, last // 2 + rows)]
    starts = [last * band // (bands - 1) for band in range(bands)]
    return [range(start, start + rows) for start in starts]


def _minus_above(here: bytes, above: bytes) -> bytes:
    """Byte by byte difference modulo 256, done as one subtraction of big integers.

    The high bit of each byte stays out of the subtraction, so that no byte borrows from the next,
    and is put right afterwards.
    """
    high = int.from_bytes(b"\x80" * len(here), "little")
    a, b = int.from_bytes(here, "little"), int.from_bytes(above, "little")
    difference = ((a | high) - (b & ~high)) ^ ((a ^ b ^ high) & high)
    return difference.to_bytes(len(here), "little")


def choose_row_filter(
    pixels: bytes | bytearray | memoryview,
    row_bytes: int,
    height: int,
    *,
    stride: int | None = None,
    bands: int = 4,
    rows: int = 16,
    level: int = 1,
) -> str:
    """Return ``"up"`` or ``"none"``, whichever makes the sampled rows smaller.

    ``pixels`` holds ``height`` rows of ``row_bytes`` bytes, each starting ``stride`` bytes after
    the one before. At most ``bands * rows`` rows are compressed, twice, however tall the image is,
    and only they (and the row above each band) decide. Equal sizes give ``"none"``, the cheaper
    filter. Use the compression ``level`` the image will be written with.

    Raises ``ValueError`` for sizes below 1, a stride shorter than a row, or too few bytes. Keeps
    no state, so any number of threads may call it.
    """
    stride = row_bytes if stride is None else stride
    if row_bytes < 1 or height < 1 or bands < 1 or rows < 1 or stride < row_bytes:
        raise ValueError("sizes must be at least 1 and the stride no shorter than a row")
    view = memoryview(pixels).cast("B")
    if len(view) < stride * (height - 1) + row_bytes:
        raise ValueError(f"{len(view)} bytes are too few for {height} rows")

    def row(y: int) -> memoryview | bytes:
        return view[y * stride : y * stride + row_bytes] if y >= 0 else bytes(row_bytes)

    plain, filtered = zlib.compressobj(level), zlib.compressobj(level)
    plain_size = filtered_size = 0
    for band in _bands(height, bands, rows):
        here = b"".join(row(y) for y in band)
        above = b"".join(row(y - 1) for y in band)
        plain_size += len(plain.compress(here))
        filtered_size += len(filtered.compress(_minus_above(here, above)))
    plain_size += len(plain.flush())
    filtered_size += len(filtered.flush())
    return "up" if filtered_size < plain_size else "none"
