"""Decode a JSON document for its structure and its strings, without converting its numbers."""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from typing import Any

_DIGITS = b"0123456789"

# ``get`` of an empty dict: a C function that takes a number's text and returns None.
_nothing: Callable[[str], None] = dict[str, None]().get


def _check(digits: str) -> None:
    """The careful hook: let ``int`` refuse what ``json.loads`` would refuse."""
    int(digits)


def _may_hold_long_integer(data: str | bytes | bytearray) -> bool:
    """Whether some run of digits is longer than ``int`` accepts.

    Such a run covers one of the places looked at, so few are looked at. Bytes in UTF-16 or UTF-32
    have zeros between their digits; for them the answer is always yes.
    """
    limit = sys.get_int_max_str_digits()
    if not 0 < limit < len(data):
        return False
    if isinstance(data, str):
        digits: Any = _DIGITS.decode()
    elif b"\0" in data[:4] or data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return True
    else:
        digits = _DIGITS
    for at in range(limit, len(data), limit + 1):
        if data[at : at + 1] in digits:
            before, after = data[at - limit : at], data[at : at + limit + 1]
            run = len(before) - len(before.rstrip(digits))
            if run + len(after) - len(after.lstrip(digits)) > limit:
                return True
    return False


def loads_without_numbers(data: str | bytes | bytearray) -> Any:
    """Return ``json.loads(data)`` with ``None`` in place of every number.

    **Numbers are placeholders**: integers and floats all read as ``None``, so they look like
    ``null``. ``NaN``, ``Infinity`` and ``-Infinity`` are names in the text, not digits, and are
    still read as floats. Everything else is as in ``json.loads``: the same objects, lists,
    strings, ``true``, ``false`` and ``null``, in the same order, and of a repeated name the last
    value.

    Exactly the documents ``json.loads`` accepts are accepted, and the errors are the same:
    ``json.JSONDecodeError``, ``UnicodeDecodeError``, ``ValueError`` for an integer with more digits
    than ``sys.get_int_max_str_digits()``, ``RecursionError`` for very deep nesting, ``TypeError``
    for other input types. Thread-safe; it does not wait.
    """
    whole = _check if _may_hold_long_integer(data) else _nothing
    return json.loads(data, parse_float=_nothing, parse_int=whole)
