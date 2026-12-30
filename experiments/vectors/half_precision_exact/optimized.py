"""Half precision numbers, as a detour through decimal text would have made them.

A vector that is written with six decimals and then stored in half precision is rounded twice: to a
decimal number, and that to a half. Rounding once gives another half for some values. Both functions
here avoid the text; only the first one gives the same bytes.
"""

from __future__ import annotations

import math
import struct
from collections.abc import Sequence


def _pack(values: Sequence[float]) -> bytes:
    if not all(map(math.isfinite, values)):
        raise ValueError("a component is NaN or infinite")
    try:
        return struct.pack(f"<{len(values)}e", *values)
    except OverflowError:
        raise ValueError("a component is too large for half precision") from None


def half_like_text(vector: Sequence[float], decimals: int = 6) -> bytes:
    """Return the vector as little-endian halves, with the bytes the detour through text gives.

    The detour is: ``format(v, f".{decimals}f")``, read back as a float, rounded to the nearest half
    with ties to even. ``round(v, decimals)`` gives the same float as writing and reading, because
    it rounds the exact binary value to decimal digits in the same way.

    Raises ``ValueError`` for NaN, infinities, values beyond the largest half (65504, after
    rounding) and ``decimals`` outside 0 to 100. Pure and safe in threads.
    """
    if type(decimals) is not int or not 0 <= decimals <= 100:
        raise ValueError(f"decimals must be an int from 0 to 100, not {decimals!r}")
    return _pack([round(float(value), decimals) for value in vector])


def half_direct(vector: Sequence[float]) -> bytes:
    """Return the vector as little-endian halves, each rounded once: the most accurate bytes.

    Raises ``ValueError`` for NaN, infinities and values beyond the largest half.
    """
    return _pack(vector)
