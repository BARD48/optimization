"""The usual way: every string that was read is kept as its own object."""

from __future__ import annotations

from typing import TypeVar

T = TypeVar("T", str, bytes)


class NoPool:
    """The pool's interface; hands back what it was given."""

    def share(self, value: T) -> T:
        return value
