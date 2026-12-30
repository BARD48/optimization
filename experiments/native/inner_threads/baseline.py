"""The usual way: the caller's own threads, each with one call for its share of the rows."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

try:
    from velopt import _native
except ImportError:  # the extension is optional
    _native = None  # type: ignore[assignment]


def _one_call(rows: memoryview, query: memoryview) -> list[float]:
    """The answers for some rows, in the thread that asks for them."""
    answers = None if _native is None else _native.dot_many(rows, query)
    if answers is None:
        answers, width, column = [], len(query), query.tolist()
        for start in range(0, len(rows), width):
            total = 0.0
            for a, b in zip(rows[start : start + width], column, strict=True):
                total += a * b
            answers.append(total)
    return answers


def dot_many(matrix: memoryview, query: memoryview, *, threads: int = 1) -> list[float]:
    """Cut the rows into one part for each thread and put the answers together again."""
    width = len(query)
    share = max(1, -(-len(matrix) // width // threads)) * width
    parts = [matrix[start : start + share] for start in range(0, len(matrix), share)]
    with ThreadPoolExecutor(threads) as pool:
        answers = pool.map(_one_call, parts, [query] * len(parts))
        return [answer for part in answers for answer in part]
