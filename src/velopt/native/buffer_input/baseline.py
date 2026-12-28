"""The usual way: keep numbers in a list and pass the list."""

from __future__ import annotations

from collections.abc import Sequence

try:
    from velopt import _native
except ImportError:  # the extension is optional
    _native = None  # type: ignore[assignment]


def sum_of_squares(values: Sequence[float]) -> float:
    """Add up the squares of a list of floats in Python."""
    total = 0.0
    for value in values:
        total += value * value
    return total


def native_from_list(values: Sequence[float]) -> float:
    """Pass the list to compiled code, which asks for and converts every object."""
    answer = _native.sum_of_squares_of_objects(values)
    if answer is None:
        raise TypeError("expected a sequence of floats")
    return answer
