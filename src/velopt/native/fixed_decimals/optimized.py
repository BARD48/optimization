"""Many floats to one text with fixed decimals, without a piece of text for each float.

The compiled code writes digits straight into the final text. The Python path at least makes one
format call for all numbers instead of one for each.
"""

from __future__ import annotations

import math
from array import array
from collections.abc import Iterable

try:
    from velopt import _native
except ImportError:  # the extension is optional
    _native = None  # type: ignore[assignment]

_MOST_DECIMALS = 17


def format_fixed(values: array | Iterable[float], decimals: int = 6, separator: str = ",") -> str:
    """Return ``separator.join(f"{value:.{decimals}f}" for value in values)``.

    The text is the same, byte for byte, with and without the extension: rounded to the nearest, and
    halves of the exact binary value to the even digit; never an exponent; the sign of a negative
    zero, and of a negative number that rounds to zero, is kept (``-0.000000``).

    Every value is converted to a float first, as ``array("d", values)`` does; an ``array("d")`` is
    used as it is. No values give an empty text.

    Raises ``ValueError`` for NaN and infinity, naming the first one's place, and for ``decimals``
    that is not an ``int`` from 0 to 17; ``TypeError`` for values that are not numbers;
    ``OverflowError`` for an ``int`` too large for a float.

    Thread-safe as long as nobody changes the array meanwhile. The compiled code copies the numbers
    and then works without the interpreter lock.
    """
    if type(decimals) is not int or not 0 <= decimals <= _MOST_DECIMALS:
        raise ValueError(f"decimals must be an int from 0 to {_MOST_DECIMALS}, not {decimals!r}")
    if not isinstance(separator, str):
        raise TypeError(f"separator must be a str, not {type(separator).__name__}")
    if not isinstance(values, array) or values.typecode != "d":
        values = array("d", values)
    text = None if _native is None else _native.join_fixed(values, decimals, separator)
    return _in_python(values, decimals, separator) if text is None else text


def _in_python(values: array, decimals: int, separator: str) -> str:
    if not all(map(math.isfinite, values)):
        place = next(at for at, value in enumerate(values) if not math.isfinite(value))
        raise ValueError(f"values[{place}] is {values[place]}, which has no decimals")
    template = separator.replace("%", "%%").join([f"%.{decimals}f"] * len(values))
    return template % tuple(values)
