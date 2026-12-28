"""The usual way: a new buffer for every operation."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager


class NewBuffers:
    """The same interface as the pool, with nothing kept."""

    @contextmanager
    def take(self, size: int) -> Iterator[memoryview]:
        if size < 0:
            raise ValueError("size must not be negative")
        yield memoryview(bytearray(size))
