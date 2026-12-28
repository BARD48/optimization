"""A function that uses an optional module if there is one, called again and again without it."""

from __future__ import annotations

from collections.abc import Callable
from types import ModuleType

from velopt.bench import Suite, Variant
from velopt.caching.absent_module import baseline, optimized

MISSING = "velopt_module_that_nobody_installs"


def _calls(get: Callable[[str], ModuleType]) -> Callable[[int], list[str]]:
    def run(count: int) -> list[str]:
        undo = optimized.remember_absent()
        if get is optimized.optional_import:
            undo = optimized.remember_absent(MISSING)
        try:
            used = []
            for _ in range(count):
                try:
                    used.append(get(MISSING).__name__)
                except ImportError as error:
                    used.append(f"{type(error).__name__}: {error.name}")
            return used
        finally:
            undo()

    return run


SUITE = Suite(
    technique="caching.absent_module",
    variants=(
        Variant("search each time", _calls(baseline.optional_import)),
        Variant("absence remembered", _calls(optimized.optional_import)),
    ),
    datasets={"small": lambda: 20, "medium": lambda: 200, "large": lambda: 1_000},
    notes="the search grows with the length of sys.path; the check and its undo are inside the "
    "timed run",
)
