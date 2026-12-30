"""How much a structure keeps alive, for this domain's benchmarks and examples."""

from __future__ import annotations

import gc
import sys
import tracemalloc
from collections.abc import Callable
from types import BuiltinFunctionType, FunctionType, ModuleType
from typing import Any

_SHARED = (type, ModuleType, FunctionType, BuiltinFunctionType)


def held_bytes(root: Any) -> int:
    """Add up ``root`` and everything reachable from it, each object once.

    Classes, functions and modules are left out: they exist anyway. An object shared inside the
    structure counts once, which is what makes sharing visible. Attributes of plain (not slotted)
    instances are only partly seen; use ``tracemalloc`` for those.
    """
    seen: set[int] = set()
    waiting, total = [root], 0
    while waiting:
        item = waiting.pop()
        if id(item) in seen or isinstance(item, _SHARED):
            continue
        seen.add(id(item))
        total += sys.getsizeof(item)
        waiting.extend(gc.get_referents(item))
    return total


def allocated_by(make: Callable[[], Any]) -> int:
    """Bytes that Python allocated for what ``make`` returns, counted while it is still alive."""
    already = tracemalloc.is_tracing()
    if not already:
        tracemalloc.start()
    try:
        gc.collect()
        before = tracemalloc.get_traced_memory()[0]
        made = make()
        gc.collect()
        after = tracemalloc.get_traced_memory()[0]
        del made
    finally:
        if not already:
            tracemalloc.stop()
    return after - before
