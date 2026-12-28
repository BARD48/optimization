"""Scale vectors to length one, with the length computed by one call in C.

``math.hypot`` takes any number of components. It adds up the squares without a Python step for each
of them, does not overflow or underflow on the way, and is more accurate than a plain sum.
"""

from __future__ import annotations

import math
import sys
from collections.abc import Iterable, Sequence

_ZERO = ("keep", "error")


def _scaled(vector: Sequence[float]) -> list[float]:
    """For lengths outside the range of ordinary floats: shift all exponents first."""
    shift = -math.frexp(max(map(abs, vector)))[1]
    moved = [math.ldexp(value, shift) for value in vector]
    norm = math.hypot(*moved)
    return [value / norm for value in moved]


def _unit(vector: Sequence[float], keep_zero: bool) -> list[float]:
    try:
        norm = math.hypot(*vector)
        if sys.float_info.min <= norm < math.inf:
            return [value / norm for value in vector]
    except OverflowError:
        raise ValueError("a component is too large for a float") from None
    if norm == 0:
        if keep_zero:
            return [float(value) for value in vector]
        raise ValueError("a vector of length zero has no direction")
    if not all(map(math.isfinite, vector)):
        raise ValueError("a component is NaN or infinite")
    return _scaled(vector)


def _check(zero: str) -> bool:
    if zero not in _ZERO:
        raise ValueError(f"zero must be one of {', '.join(_ZERO)}, not {zero!r}")
    return zero == "keep"


def normalize(vector: Sequence[float], *, zero: str = "keep") -> list[float]:
    """Return a new list with the direction of ``vector`` and Euclidean length one.

    Each component is ``value / length``, within a few units in the last place of the exact result,
    also when the squares would overflow or vanish. A vector of zeros is returned as it is
    (``zero="keep"``) or refused (``zero="error"``); an empty one counts as zeros.

    Raises ``ValueError`` for NaN, an infinity, or an integer too large for a float, and
    ``TypeError`` for components that are not numbers. ``vector`` is not changed. Thread-safe.
    """
    return _unit(vector, _check(zero))


def normalize_batch(
    vectors: Iterable[Sequence[float]], *, zero: str = "keep", same_length: bool = True
) -> list[list[float]]:
    """Return ``[normalize(vector, zero=zero) for vector in vectors]``.

    With ``same_length``, all vectors must have the same number of components. The message of each
    ``ValueError`` begins with the position of the vector; there is no partial result.
    """
    keep_zero = _check(zero)
    result: list[list[float]] = []
    for position, vector in enumerate(vectors):
        if same_length and result and len(vector) != len(result[0]):
            raise ValueError(
                f"vector {position}: {len(vector)} components, expected {len(result[0])}"
            )
        try:
            result.append(_unit(vector, keep_zero))
        except ValueError as error:
            raise ValueError(f"vector {position}: {error}") from None
    return result
