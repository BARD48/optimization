"""The usual way: one long function. After an interruption it is called again from the top."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any


def run_all(steps: Sequence[tuple[str, Callable[[Any], Any]]], state: Any = None) -> Any:
    """Every step gets the result of the one before; nothing is kept."""
    for _, step in steps:
        state = step(state)
    return state
