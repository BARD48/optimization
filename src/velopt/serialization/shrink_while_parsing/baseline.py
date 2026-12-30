"""The usual way: decode everything, then take what is needed."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from velopt.serialization.shrink_while_parsing.optimized import Kind, UnknownShape


def loads_shrunk(
    data: str | bytes | bytearray, kinds: Sequence[Kind], *, unknown: str = "keep"
) -> Any:
    """Decode the whole document, then replace records from the inside out.

    The replacing happens in place, so that each full dictionary can be freed once it is passed.
    """
    marked = [(*kind.marker, kind.shrink) for kind in kinds if kind.marker is not None]
    shaped = [
        (frozenset(kind.keys), frozenset(kind.keys) | frozenset(kind.optional), kind.shrink)
        for kind in kinds
        if kind.keys is not None
    ]

    def walk(value: Any) -> Any:
        if isinstance(value, list):
            for number, item in enumerate(value):
                value[number] = walk(item)
        elif isinstance(value, dict):
            for name, item in value.items():
                value[name] = walk(item)
            for member, word, shrink in marked:
                if member in value and value[member] == word:
                    return shrink(value)
            for required, allowed, shrink in shaped:
                if value.keys() >= required and value.keys() <= allowed:
                    return shrink(value)
            if unknown == "refuse":
                raise UnknownShape(f"an object with the members {sorted(value)} is of no kind")
        return value

    return walk(json.loads(data))
