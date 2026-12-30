"""The text of ``f"{x:.6f}"`` from an integer, but only where a proof allows it.

The formatter works with the exact value of a float, which has up to a thousand digits. Multiplying
by a million and rounding to an integer looks like a shortcut to the same digits. It is not always
one: the multiplication rounds too, and near a tie the last digit comes out differently.
"""

from __future__ import annotations

from collections.abc import Iterable

#: Below this the multiplication is wrong by less than 2**43 * 2**-53 = 2**-10.
_LARGEST = 2.0**43
#: Less than 0.5 - 2**-10.
_CLEAR = 0.499


def format_fixed(values: Iterable[float], places: int = 6) -> list[str]:
    """Exactly ``[format(value, f".{places}f") for value in values]``, for every value.

    Let s be the exact ``value * 10**places``, y the float that the multiplication gives, and n the
    integer next to y. The power of ten is exact as a float up to 22 places, so y is s rounded once
    and differs from it by at most ``abs(y) * 2**-53``. If y is below 2**43 and closer than 0.499 to
    n, then s is closer than 0.5 to n. So n is the only integer nearest to s, no matter how ties are
    treated, and its digits are the ones the formatter must write. Subtracting n from y is exact.

    Everything else goes to the formatter: values near a tie, large ones, NaN and the infinities,
    those that round to zero (the sign has to stay), and all types other than ``float``.

    ``ValueError`` unless 1 <= places <= 22. A pure function, safe in any thread.
    """
    if not 1 <= places <= 22:
        raise ValueError("places must be from 1 to 22")
    spec, scale, one = f".{places}f", 10.0**places, 10**places
    texts: list[str] = []
    for value in values:
        if type(value) is float:
            scaled = value * scale
            if -_LARGEST < scaled < _LARGEST:  # never true for NaN
                nearest = round(scaled)
                if nearest and -_CLEAR < scaled - nearest < _CLEAR:
                    digits = str(abs(nearest))
                    if -one < nearest < one:
                        digits = digits.zfill(places + 1)
                    sign = "-" if nearest < 0 else ""
                    texts.append(f"{sign}{digits[:-places]}.{digits[-places:]}")
                    continue
        texts.append(format(value, spec))
    return texts
