"""Decode a JSON object that has one huge array of numbers, and pack that array as it is read.

A list of floats holds a pointer and an object for each number. An ``array('d')`` holds the eight
bytes of the number. Here the array never exists as a list: it is read in slices, and each is
checked by the ordinary decoder and packed before the next one is read.
"""

from __future__ import annotations

import json
import re
from array import array
from typing import Any

_FULL = json.JSONDecoder()
_SPACE = r"[ \t\n\r]*"
_OPEN = re.compile(_SPACE + r"\{")
_NAME = re.compile(_SPACE + r'"([^"\\\x00-\x1f]*)"' + _SPACE + ":" + _SPACE)
_AFTER = re.compile(_SPACE + "([,}])")
_END = re.compile(_SPACE + r"\Z")

_SLICE = 1 << 14  # characters of numbers that are decoded at a time
_MANY = 256  # members; an object with more is not the kind this is for


class _Unusual(Exception):
    """Something the ordinary decoder has to see."""


def _is_exact(value: float) -> bool:
    return type(value) is float or float(value) == value


def _numbers(text: str, at: int) -> tuple[array[float], int]:
    """Read the flat array of numbers that opens at ``at``. Return it and the place behind it.

    Such an array holds no bracket and no string, so its end is the next closing bracket. If that is
    wrong, a slice is not valid by itself, or it holds something else than numbers.
    """
    end = text.find("]", at)
    numbers = array("d")
    if end < 0:
        raise _Unusual
    start = at + 1
    while True:
        comma = text.find(",", start + _SLICE, end)
        stop = end if comma < 0 else comma
        part = json.loads(f"[{text[start:stop]}]")
        kinds = set(map(type, part))
        if not kinds <= {float, int} or (not part and (comma >= 0 or numbers)):
            raise _Unusual  # other values, or nothing where a number must stand
        before = len(numbers)
        numbers.fromlist(part)
        if int in kinds and numbers[before:].tolist() != part and not all(map(_is_exact, part)):
            raise _Unusual  # an integer that no float equals
        if comma < 0:
            return numbers, end + 1
        start = comma + 1


def _spliced(text: str, name: str) -> dict[str, Any]:
    """Decode the object member by member. Raises ``_Unusual`` or ``ValueError`` when unsure."""
    opening = _OPEN.match(text)
    if opening is None:
        raise _Unusual
    document: dict[str, Any] = {}
    at = opening.end()
    for _ in range(_MANY):
        member = _NAME.match(text, at)
        if member is None:
            raise _Unusual
        at = member.end()
        if member[1] == name and text.startswith("[", at):
            document[member[1]], at = _numbers(text, at)
        else:
            document[member[1]], at = _FULL.raw_decode(text, at)
        after = _AFTER.match(text, at)
        if after is None:
            raise _Unusual
        at = after.end()
        if after[1] == "}":
            if _END.match(text, at) is None:
                raise _Unusual
            return document
    raise _Unusual


def loads_spliced(data: str | bytes | bytearray, name: str) -> Any:
    """Return ``json.loads(data)`` with the top-level member ``name`` as an ``array('d')``.

    The member becomes an array if it is a flat list of numbers. Every other member is as in
    ``json.loads``, in the same order. ``result[name].tolist()`` equals the list that
    ``json.loads`` gives; integers come back as floats of the same value.

    **Anything unusual goes to the ordinary decoder**, and then the result is exactly that of
    ``json.loads``, with the member as a list: when it holds strings, nested lists, ``null`` or an
    integer that is not exactly a float; when a top-level name is written with escapes; when the
    document is not an object, has very many members, or is not plain UTF-8.
    So a caller that needs an array checks ``isinstance(result[name], array)``.

    Raises what ``json.loads`` raises, for the same documents. Thread-safe; it does not wait.
    """
    if not isinstance(data, str | bytes | bytearray):
        raise TypeError(f"expected str, bytes or bytearray, not {type(data).__name__}")
    try:
        return _spliced(data if isinstance(data, str) else str(data, "utf-8"), name)
    except (_Unusual, ValueError, OverflowError):
        pass
    return json.loads(data)
