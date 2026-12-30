"""The usual way: read every vector in full precision and score it."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from heapq import nlargest

from velopt.indexing.reduced_precision_scan.optimized import exact_dot


def search_all(
    read: Callable[[list[int]], Sequence[Sequence[float]]],
    count: int,
    query: Sequence[float],
    k: int,
    *,
    block: int = 256,
) -> list[tuple[int, float]]:
    """The best ``k`` of ``count`` vectors, read in blocks so that they need not fit in memory."""
    scores: list[float] = []
    for start in range(0, count, block):
        vectors = read(list(range(start, min(start + block, count))))
        scores += [exact_dot(query, vector) for vector in vectors]
    return [(number, scores[number]) for number in nlargest(k, range(count), scores.__getitem__)]
