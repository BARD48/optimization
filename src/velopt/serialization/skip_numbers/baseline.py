"""The usual way: decode everything, and simply not look at the numbers."""

from __future__ import annotations

import json
from typing import Any


def loads_without_numbers(data: str | bytes | bytearray) -> Any:
    """``json.loads``: every number becomes an object, whether or not anybody reads it."""
    return json.loads(data)
