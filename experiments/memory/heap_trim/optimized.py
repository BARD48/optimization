"""Two answers to a process that stays large after a peak: trim the heap, or have no peak.

When a program frees many blocks, the C library keeps the space for the next request. If a few
living blocks lie between the free ones, the process stays as large as it was at its peak.
glibc can be asked to hand whole free pages back (``malloc_trim``). Working in chunks avoids the
question, because the peak never happens.
"""

from __future__ import annotations

import ctypes
import sys
from collections.abc import Callable, Iterable, Iterator
from functools import lru_cache
from itertools import islice
from typing import TypeVar

T = TypeVar("T")


@lru_cache(maxsize=1)
def _find_trim() -> Callable[[int], int] | None:
    if not sys.platform.startswith("linux"):
        return None
    try:
        trim = ctypes.CDLL(None).malloc_trim
    except (OSError, AttributeError):  # another C library, such as musl
        return None
    trim.argtypes, trim.restype = (ctypes.c_size_t,), ctypes.c_int
    return trim


def trim_unavailable() -> str | None:
    """Why the heap cannot be trimmed here, or ``None`` if it can."""
    return None if _find_trim() else "malloc_trim exists only in glibc on Linux"


def trim_heap() -> bool:
    """Ask the C library to return free pages. ``True`` if it returned some.

    Where that is not possible, it does nothing and returns ``False``. No living object is touched
    or moved. The call holds the allocator's locks while it walks the heap, so other threads that
    allocate wait for it.
    """
    trim = _find_trim()
    return trim is not None and trim(0) == 1


def run_and_trim(work: Callable[[], T]) -> T:
    """Return ``work()`` and trim the heap afterwards, also when it raised an error."""
    try:
        return work()
    finally:
        trim_heap()


def in_chunks(items: Iterable[T], size: int) -> Iterator[list[T]]:
    """Yield ``items`` in lists of ``size``, the last one possibly shorter."""
    if size < 1:
        raise ValueError("size must be at least 1")
    source = iter(items)
    return iter(lambda: list(islice(source, size)), [])
