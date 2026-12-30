"""The usual way: the whole text, then the whole of its bytes, then the file."""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Iterable
from typing import Any, BinaryIO


def write_json_array(
    target: str | os.PathLike[str] | BinaryIO,
    items: Iterable[Any],
    *,
    ensure_ascii: bool = True,
    separators: tuple[str, str] | None = None,
    sort_keys: bool = False,
    default: Callable[[Any], Any] | None = None,
) -> int:
    """Write ``items`` as one JSON array and return the number of bytes."""
    data = json.dumps(
        list(items),
        ensure_ascii=ensure_ascii,
        separators=separators,
        sort_keys=sort_keys,
        default=default,
    ).encode()
    if isinstance(target, str | os.PathLike):
        with open(target, "wb") as file:
            return file.write(data)
    target.write(data)
    return len(data)
