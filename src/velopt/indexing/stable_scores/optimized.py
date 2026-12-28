"""Equal scores that are equal in every bit, and an order for scores that are only nearly equal."""

from __future__ import annotations

import math
from collections.abc import Iterable
from fractions import Fraction
from typing import Any


def stable_sum(terms: Iterable[float]) -> float:
    """The sum of ``terms``, rounded once at the end.

    The result is the float nearest to the true sum, so it is the same for every order and every
    grouping of the terms. Raises ``ValueError`` if a term is NaN or infinite, and
    ``OverflowError`` if the sum is too large for a float.
    """
    held = list(terms)
    if not all(map(math.isfinite, held)):
        raise ValueError("the terms must be finite")
    try:
        total = math.fsum(held)
    except OverflowError:
        # A partial sum was too large, which depends on the order. The whole may still fit.
        total = float(sum(map(Fraction, held)))
    return total + 0.0  # -0.0 becomes 0.0


def rank_key(score: float, tie: Any, *, digits: int = 9) -> tuple[float, Any]:
    """A key for ``sorted``: the highest score first, nearly equal ones by ``tie``.

    The score is rounded to ``digits`` significant digits, so that scores which differ only by the
    rounding errors of a sum become equal. ``tie`` must be different for every item, or the order
    depends on the input again. Rounding has borders: two scores that lie on both sides of one
    stay different, however near they are. Raises ``ValueError`` for NaN and for ``digits`` outside
    1 to 17.
    """
    if not 1 <= digits <= 17:
        raise ValueError("digits must be between 1 and 17")
    if score != score:
        raise ValueError("NaN has no place in an order")
    return -float(f"{score:.{digits - 1}e}") + 0.0, tie
