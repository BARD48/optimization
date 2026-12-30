"""The exact way: score every vector."""

from __future__ import annotations

import heapq
import math
from collections.abc import Sequence
from operator import mul


def search(
    vectors: Sequence[Sequence[float]], query: Sequence[float], k: int
) -> list[tuple[int, float]]:
    """Return the ``k`` pairs of position and score with the highest scores, in order."""
    scores = [math.fsum(map(mul, query, vector)) for vector in vectors]
    best = heapq.nsmallest(k, range(len(scores)), key=lambda at: (-scores[at], at))
    return [(position, scores[position]) for position in best]
