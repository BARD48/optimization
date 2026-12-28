"""The usual way: the same again."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any, TypeVar

R = TypeVar("R")


def retry_same(
    run: Callable[..., R],
    settings: Mapping[str, Any],
    *,
    signals: Callable[[R], float],
    acceptable: float = 0,
) -> R:
    """Repeat once after an exception or a bad result, and return whatever comes."""
    try:
        value = run(**settings)
        if signals(value) <= acceptable:
            return value
    except Exception:
        return run(**settings)
    return run(**settings)
