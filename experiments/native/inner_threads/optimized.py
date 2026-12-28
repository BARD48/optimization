"""One call into compiled code that shares its work among threads of its own.

The caller stays a plain function call: no pool, no futures. The threads live as long as the call,
take parts of the rows from a common pile, and never touch a Python object.
"""

from __future__ import annotations

from array import array

try:
    from velopt import _native
except ImportError:  # the extension is optional
    _native = None  # type: ignore[assignment]

MOST_THREADS = 64


def dot_many_threads(
    matrix: array | memoryview, query: array | memoryview, *, threads: int = 1
) -> list[float]:
    """Return the dot product of ``query`` with each row of ``matrix``, in the order of the rows.

    Both are one-dimensional buffers of doubles; the rows stand one after the other. Every sum runs
    from left to right within one thread, so the answer is the same, bit for bit, for every number
    of threads, and without the extension.

    ``threads`` is the most this call may use, the calling one included. More than one must be asked
    for: other callers may be using the same cores already. If the system refuses to start a thread,
    the others do its work. Without the extension the call runs in one thread.

    The interpreter lock is released only if both buffers are views of ``bytes``, which nobody can
    write to; otherwise every other Python thread waits for this call.

    Raises ``ValueError`` for ``threads`` that is not an ``int`` from 1 to 64, for another format
    or shape, for an empty query, and for numbers that do not form whole rows.
    """
    if type(threads) is not int or not 1 <= threads <= MOST_THREADS:
        raise ValueError(f"threads must be an int from 1 to {MOST_THREADS}, not {threads!r}")
    rows, column = memoryview(matrix), memoryview(query)
    if (rows.format, rows.ndim, column.format, column.ndim) != ("d", 1, "d", 1):
        raise ValueError("matrix and query must be one-dimensional buffers of doubles ('d')")
    if not len(column) or len(rows) % len(column):
        raise ValueError(f"{len(rows)} numbers are not rows of {len(column)}")
    answers = None if _native is None else _native.dot_many(rows, column, threads)
    return _in_python(rows, column) if answers is None else answers


def _in_python(rows: memoryview, column: memoryview) -> list[float]:
    numbers, factors = rows.tolist(), column.tolist()
    answers = []
    for start in range(0, len(numbers), len(factors)):
        total = 0.0
        for a, b in zip(numbers[start : start + len(factors)], factors, strict=True):
            total += a * b
        answers.append(total)
    return answers
