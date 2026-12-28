"""The usual way: decode the whole vector, then throw most of it away."""

from __future__ import annotations

import json
import math
from typing import NoReturn


def _no_constant(name: str) -> NoReturn:
    raise ValueError(f"{name} is not a number a vector can hold")


def parse_prefix(text: str | bytes, dims: int) -> list[float]:
    """Return the first ``dims`` components of the JSON array in ``text`` as floats."""
    if type(dims) is not int or dims < 1:
        raise ValueError(f"dims must be an int of at least 1, not {dims!r}")
    values = json.loads(
        text if isinstance(text, str) else str(text, "utf-8"), parse_constant=_no_constant
    )
    if not isinstance(values, list) or any(type(value) not in (float, int) for value in values):
        raise ValueError("the text is not a flat array of numbers")
    if len(values) < dims:
        raise ValueError(f"cannot keep {dims} of {len(values)} components")
    try:
        kept = [float(value) for value in values[:dims]]
    except OverflowError:
        kept = [math.inf]
    if not all(math.isfinite(value) for value in kept):
        raise ValueError("a component is too large for a float")
    return kept
