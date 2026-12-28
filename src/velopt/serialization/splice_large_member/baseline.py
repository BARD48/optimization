"""The usual way: decode everything into lists and floats, then pack the one large list."""

from __future__ import annotations

import json
from array import array
from typing import Any


def loads_spliced(data: str | bytes | bytearray, name: str) -> Any:
    """``json.loads``, and the member as an ``array('d')`` if it is a flat list of numbers."""
    document = json.loads(data)
    if isinstance(document, dict) and isinstance(document.get(name), list):
        values = document[name]
        if all(type(value) is float or (type(value) is int and _exact(value)) for value in values):
            document[name] = array("d", values)
    return document


def _exact(value: int) -> bool:
    try:
        return float(value) == value
    except OverflowError:
        return False
