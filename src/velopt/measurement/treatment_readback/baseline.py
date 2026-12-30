"""The usual way: write the setting, run, and believe that it was in effect."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import TypeVar

T = TypeVar("T")


@contextmanager
def trusted_arm(expected: T, apply: Callable[[T], object]) -> Iterator[None]:
    """Apply the setting and run the block. The arm always counts."""
    apply(expected)
    yield
