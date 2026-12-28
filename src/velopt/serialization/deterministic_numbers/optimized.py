"""One way to write a number, so that equal values give equal text.

``str``, ``repr``, ``%g`` and f-strings write the same value as ``1``, ``1.0``, ``1e+00`` or
``1.0000000000000000``. Text that is compared, hashed or used as a key needs a single contract.
"""

from __future__ import annotations

import math
from collections.abc import Iterable


def _as_float(value: float) -> float:
    """The value as a plain ``float``, or an error if that would change or invent something."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise TypeError(f"expected an int or a float, not {type(value).__name__}")
    try:
        number = float(value)
    except OverflowError:
        raise ValueError("the integer is too large for a float") from None
    if not math.isfinite(number):
        raise ValueError(f"{number} has no agreed text")
    if number != value:
        raise ValueError(f"the integer {value} is not exactly a float")
    return number


def _check_decimals(decimals: int | None) -> None:
    if decimals is not None and (type(decimals) is not int or not 0 <= decimals <= 100):
        raise ValueError(f"decimals must be None or an int from 0 to 100, not {decimals!r}")


def _write(number: float, decimals: int | None, keep_negative_zero: bool) -> str:
    text = float.__repr__(number) if decimals is None else f"{number:.{decimals}f}"
    if text[0] == "-" and not keep_negative_zero and not text.strip("-0."):
        return text[1:]
    return text


def format_number(
    value: float, *, decimals: int | None = None, keep_negative_zero: bool = True
) -> str:
    """Return the one text of ``value``.

    Without ``decimals``: the fewest significant digits that read back to exactly the same float,
    as Python's ``repr`` writes them. There is always a point or an exponent: ``1.0``, ``0.1``,
    ``1e+16``, ``5e-324``. ``float(text)`` has the same bits as the value.

    With ``decimals``: exactly that many digits after the point and never an exponent, rounded half
    to even on the exact binary value. So ``2.675`` with two decimals is ``2.67``, because the float
    is a little below 2.675. Different values may share a text.

    ``keep_negative_zero=False`` writes ``-0.0`` as ``0.0``, and with ``decimals`` also a negative
    number whose digits are all zero. Choose it when texts are keys and ``0.0 == -0.0`` should hold
    for them too.

    An ``int`` is written like the float of the same value, so ``1`` and ``1.0`` agree. Subclasses
    of ``float`` are written like a plain float.

    Raises ``ValueError`` for NaN, an infinity, an integer that is not exactly a float, and
    ``decimals`` outside 0 to 100; ``TypeError`` for ``bool`` and everything that is not a number.
    Pure: no locale, no context, safe in threads.
    """
    _check_decimals(decimals)
    return _write(_as_float(value), decimals, keep_negative_zero)


def format_numbers(
    values: Iterable[float], *, decimals: int | None = None, keep_negative_zero: bool = True
) -> list[str]:
    """Return ``[format_number(value, ...) for value in values]``. The first bad value raises."""
    _check_decimals(decimals)
    return [_write(_as_float(value), decimals, keep_negative_zero) for value in values]
