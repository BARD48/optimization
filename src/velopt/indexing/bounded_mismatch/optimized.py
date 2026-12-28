"""Decide whether two sequences differ in at most ``limit`` places without counting the rest."""

from __future__ import annotations

from collections.abc import Sequence
from itertools import islice
from operator import ne
from typing import Any

_NONE_LEFT = object()


def within_mismatches(a: Sequence[Any], b: Sequence[Any], limit: int) -> bool:
    """Whether ``a`` and ``b`` have at most ``limit`` mismatches.

    A mismatch is a place where the elements differ; each element one sequence has beyond the end
    of the other counts as one more. Reading stops at the mismatch that decides. The elements are
    compared with ``!=``. Raises ``ValueError`` for a negative ``limit``.
    """
    if limit < 0:
        raise ValueError("limit must not be negative")
    left = limit - abs(len(a) - len(b))
    if left < 0:
        return False
    mismatches = filter(None, map(ne, a, b))
    # Skip as many mismatches as are allowed; one more after them is too many.
    return next(islice(mismatches, left, None), _NONE_LEFT) is _NONE_LEFT
