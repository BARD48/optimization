"""The usual way: when the fast route fails, do the whole operation again the other way."""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def native_or_again(
    read: Callable[[], bytes],
    native: Callable[[bytes], T | None],
    python: Callable[[bytes], T],
) -> T:
    """Read and try the fast route; if that does not work, read again and use the general one."""
    try:
        answer = native(read())
    except Exception:
        answer = None
    return python(read()) if answer is None else answer
