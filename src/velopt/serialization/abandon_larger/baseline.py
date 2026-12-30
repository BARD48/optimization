"""The usual way: finish every alternative and keep the shortest."""

from __future__ import annotations

from collections.abc import Sequence

from velopt.serialization.abandon_larger.optimized import Alternative, Smallest


def smallest(alternatives: Sequence[Alternative]) -> Smallest:
    """``min`` keeps the first of equal ones; only two outputs are alive at a time."""
    results = (Smallest(index, b"".join(start())) for index, start in enumerate(alternatives))
    return min(results, key=lambda result: len(result.data))
