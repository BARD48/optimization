"""The usual way: put a timer around the import statement of the running program."""

from __future__ import annotations

import importlib
import sys
import time

from velopt.measurement.import_cost.optimized import ImportCost


def import_cost(module: str) -> ImportCost:
    """Time and newly loaded modules here and now, where most of them are loaded already."""
    before, start = len(sys.modules), time.perf_counter()
    try:
        importlib.import_module(module)
    except ImportError as error:
        return ImportCost(module, error=f"{type(error).__name__}: {error}")
    seconds = time.perf_counter() - start
    return ImportCost(module, seconds=seconds, modules=len(sys.modules) - before)
