"""The usual way: write all of it, then cut."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any


def dumps_limited(
    value: Any,
    limit: int,
    *,
    ensure_ascii: bool = True,
    separators: tuple[str, str] | None = None,
    sort_keys: bool = False,
    default: Callable[[Any], Any] | None = None,
) -> tuple[str, bool]:
    """Return the first ``limit`` characters and whether more would follow."""
    if limit < 0:
        raise ValueError(f"limit must not be negative, not {limit}")
    text = json.dumps(
        value,
        ensure_ascii=ensure_ascii,
        separators=separators,
        sort_keys=sort_keys,
        default=default,
    )
    return text[:limit], len(text) > limit
