"""The detour itself: write decimals, read them, and round to half precision."""

from __future__ import annotations

import struct
from collections.abc import Sequence


def half_through_text(vector: Sequence[float], decimals: int = 6) -> bytes:
    """Return the vector as little-endian halves after a trip through decimal text."""
    text = ",".join(f"{value:.{decimals}f}" for value in vector)
    values = [float(part) for part in text.split(",")] if text else []
    return struct.pack(f"<{len(values)}e", *values)
