"""Dot products of one query with many rows, with one call into compiled code for many rows.

A call from Python into compiled code has a fixed price: arguments are checked, buffers are opened
and closed, a result object is made. For a short row that price is higher than the arithmetic. So
the rows cross the border together.
"""

from __future__ import annotations

from array import array
from collections.abc import Iterable, Iterator, Sequence

try:
    from velopt import _native
except ImportError:  # the extension is optional
    _native = None  # type: ignore[assignment]

#: A buffer of doubles (``array("d")``, a ``memoryview`` of format ``"d"``), or plain floats.
Doubles = array | memoryview | Sequence[float]


def _view(values: Doubles) -> memoryview:
    """The doubles as a one-dimensional view; plain sequences are converted once."""
    try:
        view = memoryview(values)  # type: ignore[arg-type]
    except TypeError:
        return memoryview(array("d", values))
    if view.format != "d" or view.ndim != 1:
        raise ValueError(f"expected one dimension of doubles ('d'), not {view.format!r}")
    return view


def _in_python(matrix: memoryview, query: memoryview) -> list[float]:
    numbers, column = matrix.tolist(), query.tolist()
    answers = []
    for start in range(0, len(numbers), len(column)):
        total = 0.0
        for a, b in zip(numbers[start : start + len(column)], column, strict=True):
            total += a * b
        answers.append(total)
    return answers


def dot_many(matrix: Doubles, query: Doubles) -> list[float]:
    """Return the dot product of ``query`` with each row of ``matrix``, in the order of the rows.

    ``matrix`` holds the rows one after the other, each as long as ``query``. Buffers of doubles are
    read where they are; a list of floats is converted first.

    Each sum starts at ``0.0`` and runs from left to right in plain doubles, without fused
    multiply-add or compensation. The numbers are therefore the same, bit for bit, with and without
    the extension. (``sum`` and ``math.sumprod`` round differently.)

    Raises ``ValueError`` for an empty query, a matrix that is not a whole number of rows, or a
    buffer of another format; ``TypeError`` for values that are not numbers.

    Thread-safe as long as nobody writes to the buffers meanwhile. The compiled code keeps the
    interpreter lock, except when both arguments are views of ``bytes``, which cannot change.
    """
    rows, column = _view(matrix), _view(query)
    if not len(column) or len(rows) % len(column):
        raise ValueError(f"{len(rows)} numbers are not rows of {len(column)}")
    answers = None if _native is None else _native.dot_many(rows, column)
    return _in_python(rows, column) if answers is None else answers


def dot_each(rows: Iterable[Doubles], query: Doubles, *, batch: int = 256) -> Iterator[float]:
    """Yield the dot product of ``query`` with each row, for rows that arrive one by one.

    Up to ``batch`` rows are gathered, copied into one buffer and answered with one call. So the
    first answer comes after ``batch`` rows, or at the end of ``rows``; no more rows than that are
    held. Raises ``ValueError`` at a row of another length than the query, after the answers for all
    rows before it. Not for use by several threads at once, like any generator.
    """
    if batch < 1:
        raise ValueError("batch must be at least 1")
    column = _view(query)
    if not len(column):
        raise ValueError("the query is empty")
    return _in_batches(rows, column, batch)


def _in_batches(rows: Iterable[Doubles], column: memoryview, batch: int) -> Iterator[float]:
    waiting = array("d")
    for number, row in enumerate(rows):
        if len(row) != len(column):
            yield from dot_many(waiting, column)
            raise ValueError(f"row {number} has {len(row)} numbers, the query {len(column)}")
        waiting.extend(row)
        if len(waiting) >= batch * len(column):
            yield from dot_many(waiting, column)
            waiting = array("d")
    yield from dot_many(waiting, column)
