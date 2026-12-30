"""Other settings of Python's cycle collector for one block of code."""

from __future__ import annotations

import gc
from collections.abc import Iterator
from contextlib import contextmanager


@contextmanager
def tuned_collector(threshold: int = 100_000, *, freeze: bool = False) -> Iterator[None]:
    """Collect only after ``threshold`` new container objects while the block runs.

    Building a large structure makes many objects and no garbage, yet the collector looks through
    the new ones every few hundred or thousand. ``threshold=0`` stops automatic collections in the
    block. ``freeze`` also takes all objects that exist already out of its sight until the end.

    The old thresholds are restored when the block ends, also by an exception; whether the
    collector is enabled is not touched. Blocks may be nested. The settings belong to the whole
    process: two threads that use this at overlapping times restore them in the wrong order, so
    use it from one thread.
    """
    if threshold < 0:
        raise ValueError("threshold must not be negative")
    before = gc.get_threshold()
    gc.set_threshold(threshold, *before[1:])
    try:
        if freeze:
            gc.freeze()
        yield
    finally:
        if freeze:
            gc.unfreeze()
        gc.set_threshold(*before)
