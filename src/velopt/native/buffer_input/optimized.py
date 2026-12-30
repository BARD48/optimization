"""Hand numbers to compiled code as a buffer, not as a list of objects.

A list of floats is a list of pointers to float objects. Compiled code has to ask Python for each
object and convert it. An ``array("d")`` holds the same numbers side by side as plain doubles, and
the buffer protocol lets compiled code read them in place, without a copy.
"""

from __future__ import annotations

from array import array
from collections.abc import Iterable

try:
    from velopt import _native
except ImportError:  # the extension is optional
    _native = None  # type: ignore[assignment]


def sum_of_squares(values: array | memoryview | Iterable[float]) -> float:
    """Return the sum of the squares, added from left to right in plain doubles.

    A buffer of doubles (``array("d")``, a ``memoryview`` of format ``"d"``, read-only or not) is
    read in place by the compiled code. Views it cannot read that way, because they have gaps
    (``view[::2]``) or do not start at a multiple of eight bytes, and any other iterable of numbers
    are read by Python. The result is the same, bit for bit.

    Raises ``ValueError`` for a buffer of another format or with more than one dimension, because
    its bytes would be taken for numbers, and ``TypeError`` for values that are not numbers. The sum
    can overflow to infinity, as floats do.

    The buffer is released before the function returns, also after an error. The compiled code
    keeps the interpreter lock while it reads, so no other Python thread can write in between;
    native code of other libraries could.
    """
    try:
        view = memoryview(values)  # type: ignore[arg-type]
    except TypeError:
        return _in_python(values)
    with view:
        if view.format != "d" or view.ndim != 1:
            raise ValueError(
                f"expected one dimension of doubles ('d'), "
                f"not {view.ndim} of {view.format!r}; convert with array('d', values)"
            )
        total = None if _native is None else _native.sum_of_squares(view)
        return _in_python(view) if total is None else total


def _in_python(values: Iterable[float]) -> float:
    total = 0.0
    for value in values:
        total += value * value
    return total
