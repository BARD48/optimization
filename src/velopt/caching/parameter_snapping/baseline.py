"""The usual way: the parameter goes into the key exactly as it was asked for."""

from __future__ import annotations

from collections.abc import Sequence


def exact(value: float, allowed: Sequence[float]) -> float:
    """The value itself. ``allowed`` is not looked at."""
    return value
