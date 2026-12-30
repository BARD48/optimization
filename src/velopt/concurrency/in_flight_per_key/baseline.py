"""The usual way: only the limit for all. Who takes the places makes no difference."""

from __future__ import annotations

from collections.abc import Hashable, Iterator
from contextlib import contextmanager


class NoKeyLimit:
    """Admits everybody and leaves the rest to the global limit behind it."""

    @contextmanager
    def admit(self, key: Hashable) -> Iterator[None]:
        yield
