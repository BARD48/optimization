"""The usual way: the collector keeps its default settings."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager


@contextmanager
def default_collector() -> Iterator[None]:
    yield
