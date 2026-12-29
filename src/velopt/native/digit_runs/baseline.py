"""The usual way: split the text and hold each entry against a regular expression."""

from __future__ import annotations

import re

_NUMBER = re.compile(rb"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")


def count_numbers(data: bytes, separator: bytes = b",") -> int:
    """Return how many numbers the list has. Every entry becomes an object and a match."""
    if not data:
        return 0
    entries = data.split(separator)
    for number, entry in enumerate(entries):
        if not _NUMBER.fullmatch(entry):
            raise ValueError(f"entry {number} is not a number: {entry[:40]!r}")
    return len(entries)
