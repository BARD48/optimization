"""Find similar vectors by their signs first, and score only the best candidates exactly.

One bit for each component tells whether it is positive. Vectors that point in a similar direction
agree in most of these bits, and a Python integer compares all of them at once.
"""

from __future__ import annotations

import heapq
import math
from collections.abc import Sequence
from operator import mul


def _signs(vector: Sequence[float]) -> int:
    return int("".join(["1" if value > 0 else "0" for value in vector]) or "0", 2)


def exact_score(left: Sequence[float], right: Sequence[float]) -> float:
    """The dot product, rounded once, whatever the Python version is."""
    return math.fsum(map(mul, left, right))


class SignIndex:
    """Vectors with a bit pattern for each. Search is approximate; the scores it returns are exact.

    The vectors are kept by reference and must not change. Searching does not modify the index, so
    threads can share it.
    """

    def __init__(self, vectors: Sequence[Sequence[float]]) -> None:
        if len({len(vector) for vector in vectors}) > 1:
            raise ValueError("the vectors have different lengths")
        self._vectors = vectors
        self._codes = [_signs(vector) for vector in vectors]

    def search(
        self, query: Sequence[float], k: int, *, pool: int | None = None
    ) -> list[tuple[int, float]]:
        """Return up to ``k`` pairs of position and exact score, the highest score first.

        ``pool`` candidates with the fewest different signs are scored exactly; by default ten times
        ``k``. **A true neighbour outside the pool is missed**, and nothing in the result shows it.
        With a pool as large as the index, the result is that of an exact scan. Equal scores are
        ordered by position. ``ValueError`` for ``k`` or ``pool`` below 1, a pool smaller than
        ``k``, or a query of another length than the vectors.
        """
        pool = 10 * k if pool is None else pool
        if k < 1 or pool < k:
            raise ValueError(f"expected 1 <= k <= pool, not k={k} and pool={pool}")
        if not self._vectors:
            return []
        if len(query) != len(self._vectors[0]):
            raise ValueError(f"expected {len(self._vectors[0])} components, got {len(query)}")
        code = _signs(query)
        distances = [(code ^ other).bit_count() for other in self._codes]
        nearest = heapq.nsmallest(pool, range(len(distances)), key=distances.__getitem__)
        scored = [(position, exact_score(query, self._vectors[position])) for position in nearest]
        return sorted(scored, key=lambda pair: (-pair[1], pair[0]))[:k]
