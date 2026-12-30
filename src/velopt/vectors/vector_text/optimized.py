"""Write a vector as text with one format template for all its components.

``"%.6f" % value`` for each component makes a small string each time, and ``join`` copies them all.
A template with as many ``%.6f`` as the vector has components writes them into one buffer.
"""

from __future__ import annotations

from collections.abc import Sequence
from functools import lru_cache


@lru_cache(maxsize=32)
def _template(components: int, decimals: int | None) -> str:
    one = "%r" if decimals is None else f"%.{decimals}f"
    return "[" + ",".join([one] * components) + "]"


def _as_floats(vector: Sequence[float]) -> tuple[float, ...]:
    """Plain floats: integers are converted, and subclasses lose a ``repr`` of their own."""
    for value in vector:
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise TypeError(f"a component is {type(value).__name__}, not a number")
    try:
        return tuple(map(float, vector))
    except OverflowError:
        raise ValueError("a component is too large for a float") from None


def vector_text(vector: Sequence[float], *, decimals: int | None = None) -> str:
    """Return ``"[v,v,...]"`` without spaces, as vector columns of databases read it.

    Without ``decimals``, each component is ``repr(float(v))``: the shortest digits that read back
    to the same float, with an exponent for very large and very small ones. With ``decimals``, it
    is ``format(float(v), f".{decimals}f")``: that many digits after the point, rounded half to
    even on the exact binary value, and never an exponent. The sign of ``-0.0`` is kept in both
    cases. An integer is written like the nearest float: ``1`` gives ``1.0``.

    Raises ``ValueError`` for NaN, an infinity, an integer too large for a float, and ``decimals``
    outside 0 to 100; ``TypeError`` for components that are not numbers, including ``bool``. An
    empty vector gives ``"[]"``.

    Thread-safe. Templates are kept for the last 32 pairs of length and ``decimals``.
    """
    if decimals is not None and (type(decimals) is not int or not 0 <= decimals <= 100):
        raise ValueError(f"decimals must be None or an int from 0 to 100, not {decimals!r}")
    values = tuple(vector)
    if set(map(type, values)) - {float}:
        values = _as_floats(values)
    text = _template(len(values), decimals) % values
    if "n" in text:  # "nan" or "inf"; digits, signs, points and exponents hold no "n"
        raise ValueError("a component is NaN or infinite")
    return text
