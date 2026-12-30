"""The usual way: call every time, and wait for the time-out every time."""

from __future__ import annotations

from collections.abc import Hashable, Iterator
from contextlib import contextmanager


class AlwaysCall:
    """The same interface; it never refuses."""

    @contextmanager
    def guard(self, key: Hashable = None) -> Iterator[None]:
        yield
