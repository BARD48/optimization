"""The usual way: one arm after the other, on whatever the last one left behind."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import TypeVar

T = TypeVar("T")


def run_back_to_back(arms: Mapping[str, Callable[[], T]]) -> dict[str, T]:
    """The result of each arm, in order."""
    return {name: arm() for name, arm in arms.items()}
