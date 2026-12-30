"""Lists of numbers checked by compiled code that takes long runs of digits eight at a time.

The first twelve digits of a run are looked at one by one, because most runs end there and a
processor is good at guessing the end of a short loop. What is longer is read as words of eight
bytes. An exclusive or turns the digits into the values from 0 to 9, one addition sets the top bit
of every byte that is no digit, and the lowest of these bits says where the run ends. All of that is
ordinary integer arithmetic; it needs no special instructions of a processor.
"""

from __future__ import annotations

import re

try:
    from velopt import _native
except ImportError:  # the extension is optional
    _native = None  # type: ignore[assignment]

_NUMBER = rb"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?"
_IN_NUMBERS = b"0123456789+-.eE"


class NumberListError(ValueError):
    """An entry of the list is not a number. ``position`` is the byte where the entry starts."""

    def __init__(self, message: str, position: int):
        super().__init__(message)
        self.position = position


def _by_regex(data: bytes, separator: bytes) -> int:
    """The same without the extension, and the way to the place where a list is wrong.

    One expression runs over all entries that a separator follows. It never gives an entry back
    (``*+``), so it makes no objects and needs no memory for them. What it leaves is the last entry,
    or the first wrong one.
    """
    if not data:
        return 0
    followed = re.compile(rb"(?:%b%b)*+" % (_NUMBER, re.escape(separator))).match(data)
    start = followed.end() if followed else 0
    if not re.compile(_NUMBER).fullmatch(data, start):
        shown = data[start : start + 40].split(separator)[0]
        raise NumberListError(f"the entry at byte {start} is not a number: {shown!r}", start)
    return data.count(separator) + 1


def count_numbers(data: bytes, separator: bytes = b",") -> int:
    """Check that ``data`` is a list of numbers and return how many there are.

    A number is written as in JSON: no sign but ``-``, no leading zeros, digits on both sides of a
    point, and an exponent if wanted. Exactly one ``separator`` stands between two numbers, spaces
    are not allowed, and an empty text is a list of none. No number is converted, so neither its
    size nor its precision matters.

    Raises :class:`NumberListError` with the position of the first wrong entry; ``ValueError`` for a
    separator that is not one byte or may be part of a number; ``TypeError`` if ``data`` is not
    ``bytes``. The answer is the same with and without the extension, which works without the
    interpreter lock.
    """
    if not isinstance(data, bytes):
        raise TypeError(f"expected bytes, got {type(data).__name__}")
    if len(separator) != 1 or separator in _IN_NUMBERS:
        raise ValueError(f"not a separator of one byte that no number holds: {separator!r}")
    if _native is not None:
        count = _native.count_numbers(data, separator[0], "mixed")
        if count is not None:
            return count
    return _by_regex(data, separator)
