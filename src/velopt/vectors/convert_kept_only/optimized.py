"""Read the first components of a vector from JSON without converting the others to floats.

Turning decimal digits into a float is the slow part of reading numbers. The decoder can hand over
the digits instead; it has checked them by then, so whatever is cut off is still known to be valid.
"""

from __future__ import annotations

import json
import math
from typing import NoReturn


def _no_constant(name: str) -> NoReturn:
    raise ValueError(f"{name} is not a number a vector can hold")


# Floats become bytes. JSON strings are never bytes, so the two cannot be confused.
_DECODER = json.JSONDecoder(parse_float=str.encode, parse_constant=_no_constant)
_NUMBERS = {bytes, int}


def parse_prefix(text: str | bytes, dims: int) -> list[float]:
    """Return the first ``dims`` components of the JSON array in ``text`` as floats.

    Equals ``[float(v) for v in json.loads(text)[:dims]]``, bit by bit. ``text`` holds one flat
    array of numbers; bytes are strict UTF-8. The whole text is checked: a component that is cut
    off must be a well-formed number too, but as it is not converted, it may be too large for a
    float.

    Raises ``ValueError`` for anything else than such an array (``json.JSONDecodeError`` and
    ``UnicodeDecodeError`` are ``ValueError``s), for ``NaN`` and infinities, for a kept component
    too large for a float, for ``dims`` below 1, and for an array with fewer than ``dims``
    components. ``RecursionError`` for very deep nesting. Thread-safe; it does not wait.
    """
    if type(dims) is not int or dims < 1:
        raise ValueError(f"dims must be an int of at least 1, not {dims!r}")
    values = _DECODER.decode(text if isinstance(text, str) else str(text, "utf-8"))
    if type(values) is not list or not _NUMBERS.issuperset(map(type, values)):
        raise ValueError("the text is not a flat array of numbers")
    if len(values) < dims:
        raise ValueError(f"cannot keep {dims} of {len(values)} components")
    try:
        kept = list(map(float, values[:dims]))
    except OverflowError:
        kept = [math.inf]
    if not all(map(math.isfinite, kept)):
        raise ValueError("a component is too large for a float")
    return kept
