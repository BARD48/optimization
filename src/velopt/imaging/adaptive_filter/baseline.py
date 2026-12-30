"""The usual way: one filter for every image, decided once when the program was written."""

from __future__ import annotations


def choose_row_filter(
    pixels: bytes | bytearray | memoryview, row_bytes: int, height: int, **_: object
) -> str:
    """Always ``"none"``: right for text, a poor choice for photographs."""
    return "none"
