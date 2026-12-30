"""Similarity search that keeps one byte per component in memory instead of eight.

The rounded copies are good enough to tell which vectors may be among the best. Only these are read
in full precision, from wherever they are stored, and their exact scores decide the order.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from heapq import nlargest
from operator import mul
from typing import Any

#: Products of larger components could leave the range of a float.
_LARGEST = 1e100
_ZERO = 128  # the byte that stands for 0
_QUERY_STEPS = 1023

_sumprod: Callable[[Any, Any], float] | None = getattr(math, "sumprod", None)  # Python 3.12


def exact_dot(left: Sequence[float], right: Sequence[float]) -> float:
    """The dot product in full precision, as the search reports it."""
    if _sumprod is not None:
        return float(_sumprod(left, right))
    return math.fsum(map(mul, left, right))


def _whole_dot(left: Sequence[int], right: bytes) -> int:
    if _sumprod is not None:
        return int(_sumprod(left, right))
    return sum(map(mul, left, right))


class NarrowIndex:
    """Vectors as bytes, numbered 0, 1, 2 and so on in the order they are added.

    ``read(numbers)`` returns the exact vectors with these numbers, in the same order, for example
    from a file or a database. The index keeps none of them. Similarity is the dot product; for the
    cosine, normalise the vectors before they are stored and added.

    Any number of threads may search at the same time, but not while a vector is being added.
    """

    def __init__(
        self, dimensions: int, read: Callable[[list[int]], Sequence[Sequence[float]]]
    ) -> None:
        if dimensions < 1:
            raise ValueError("dimensions must be at least 1")
        self._dimensions = dimensions
        self._read = read
        self._rows: list[bytes] = []
        self._scales: list[float] = []

    def __len__(self) -> int:
        return len(self._rows)

    def add(self, vector: Sequence[float]) -> int:
        """Keep a rounded copy and return its number. ``ValueError`` if a component is not finite.

        The largest component of each vector becomes 127, so a few very large components leave
        little precision for the others.
        """
        largest = self._largest(vector)
        steps = 127 / largest if largest > 1e-300 else 0.0
        self._rows.append(bytes([round(value * steps) + _ZERO for value in vector]))
        self._scales.append(largest / 127)
        return len(self._rows) - 1

    def search(
        self, query: Sequence[float], k: int, *, pool: int | None = None
    ) -> list[tuple[int, float]]:
        """The best ``k`` as (number, exact score), highest score first, equal ones by number.

        The ``pool`` best by rounded score are read and scored exactly; by default four times ``k``
        and at least 20 more than ``k``. A true neighbour outside the pool is missed. With a pool
        as large as the index, the answer is that of an exact scan.
        """
        if k < 0:
            raise ValueError("k must not be negative")
        pool = max(4 * k, k + 20) if pool is None else pool
        if pool < k:
            raise ValueError("pool must not be smaller than k")
        largest = self._largest(query)
        if k == 0 or not self._rows:
            return []
        numbers = self._candidates(query, largest, pool)
        vectors = self._read(numbers)
        if len(vectors) != len(numbers):
            raise ValueError(f"read returned {len(vectors)} vectors, not {len(numbers)}")
        scored = []
        for number, vector in zip(numbers, vectors, strict=True):
            self._largest(vector)
            scored.append((number, exact_dot(query, vector)))
        scored.sort(key=lambda pair: (-pair[1], pair[0]))
        return scored[:k]

    def _candidates(self, query: Sequence[float], largest: float, pool: int) -> list[int]:
        if pool >= len(self._rows):
            return list(range(len(self._rows)))
        steps = _QUERY_STEPS / largest if largest > 1e-300 else 0.0
        rounded = [round(value * steps) for value in query]
        shift = _ZERO * sum(rounded)
        rough = [
            (_whole_dot(rounded, row) - shift) * scale
            for row, scale in zip(self._rows, self._scales, strict=True)
        ]
        return nlargest(pool, range(len(rough)), key=rough.__getitem__)

    def _largest(self, vector: Sequence[float]) -> float:
        """The largest absolute component, after checking that the vector can be used."""
        if len(vector) != self._dimensions:
            raise ValueError(f"expected {self._dimensions} components, got {len(vector)}")
        high, low = max(vector), min(vector)
        # A NaN hides from max and min, but not from a sum.
        if not (high <= _LARGEST and low >= -_LARGEST) or math.isnan(sum(vector)):
            raise ValueError("components must be finite and not beyond 1e100")
        return float(max(high, -low))
