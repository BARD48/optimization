"""Turn BGR into RGB (or back) by copying whole channels at once.

Renderers and cameras often deliver blue first. In a buffer of pixels, all red bytes lie a fixed
step apart, and so do all blue ones. Two slice assignments with that step exchange them inside the
interpreter's C code; no Python runs per pixel and no image library is needed.
"""

from __future__ import annotations


def swap_red_blue(
    pixels: bytes | bytearray | memoryview,
    width: int,
    height: int,
    channels: int = 3,
    *,
    stride: int | None = None,
) -> bytearray:
    """Return a copy of ``pixels`` with the first and third byte of every pixel exchanged.

    ``channels`` is 3 or 4; a fourth byte (alpha or filler) stays where it is. ``stride`` is the
    distance between two rows in bytes; the padding behind each row is copied unchanged, and the
    last row may come without it. Doing it twice gives the original back.

    Raises ``ValueError`` when the numbers do not fit the buffer. The input is not changed, and the
    function keeps no state, so any number of threads may call it.
    """
    if channels not in (3, 4):
        raise ValueError(f"channels must be 3 or 4, not {channels}")
    if width < 1 or height < 1:
        raise ValueError(f"an image cannot be {width} x {height}")
    row = width * channels
    stride = row if stride is None else stride
    if stride < row:
        raise ValueError(f"a row needs {row} bytes, the stride is {stride}")
    out = bytearray(pixels)
    shortest = stride * (height - 1) + row
    if not shortest <= len(out) <= stride * height:
        raise ValueError(f"expected {shortest} to {stride * height} bytes, got {len(out)}")
    if stride == row:
        first = out[0::channels]
        out[0::channels] = out[2::channels]
        out[2::channels] = first
        return out
    for start in range(0, height * stride, stride):
        line = out[start : start + row]
        out[start : start + row : channels] = line[2::channels]
        out[start + 2 : start + row : channels] = line[0::channels]
    return out
