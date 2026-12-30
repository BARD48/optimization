"""The usual way: the highest level, by habit, whatever the picture is."""

from __future__ import annotations


def choose_level(sample: bytes | bytearray | memoryview) -> int:
    """Return 9 without looking at the sample."""
    if len(sample) == 0:
        raise ValueError("the sample is empty")
    return 9
