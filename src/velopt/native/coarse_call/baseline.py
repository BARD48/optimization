"""The usual way: a small function for one row, called once for each row."""

from __future__ import annotations

from collections.abc import Callable

try:
    from velopt import _native
except ImportError:  # the extension is optional
    _native = None  # type: ignore[assignment]

OneRow = Callable[[memoryview, memoryview], float]


def python_row(row: memoryview, query: memoryview) -> float:
    """The dot product of one row, in Python."""
    total = 0.0
    for a, b in zip(row, query, strict=True):
        total += a * b
    return total


def native_row(row: memoryview, query: memoryview) -> float:
    """The dot product of one row, in compiled code: one crossing of the border for each row."""
    answer = _native.dot_many(row, query)
    if answer is None:
        raise ValueError("expected two buffers of doubles of the same length")
    return answer[0]


def dot_many(matrix: memoryview, query: memoryview, one_row: OneRow = python_row) -> list[float]:
    """Cut the matrix into rows and ask for each of them."""
    width = len(query)
    return [one_row(matrix[start : start + width], query) for start in range(0, len(matrix), width)]
