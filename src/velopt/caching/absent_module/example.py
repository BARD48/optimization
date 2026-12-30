"""Count how often the import system searches for a module that is not there."""

from __future__ import annotations

import sys
from collections.abc import Callable
from types import ModuleType
from typing import Any

from velopt.caching.absent_module import optional_import, remember_absent
from velopt.caching.absent_module.baseline import optional_import as usual_import

MISSING = "velopt_module_that_nobody_installs"


class _Counter:
    """Stands first among the finders, counts and finds nothing."""

    def __init__(self) -> None:
        self.searches = 0

    def find_spec(self, name: str, path: Any = None, target: Any = None) -> None:
        self.searches += name == MISSING


def _searches(get: Callable[[str], ModuleType], calls: int) -> int:
    counter = _Counter()
    sys.meta_path.insert(0, counter)  # type: ignore[arg-type]
    try:
        for _ in range(calls):
            try:
                get(MISSING)
            except ImportError:
                continue
        return counter.searches
    finally:
        sys.meta_path.remove(counter)  # type: ignore[arg-type]


def main() -> None:
    print("1000 calls that would use an optional module, which is not installed")
    print(f"plain import:    {_searches(usual_import, 1000):>4} searches")
    print(f"optional_import: {_searches(optional_import, 1000):>4} searches")
    sys.modules.pop(MISSING, None)

    undo = remember_absent(MISSING, "json")
    print(f"json is installed and stays usable: {optional_import('json').__name__}")
    undo()
    print(f"undone: {MISSING not in sys.modules}")


if __name__ == "__main__":
    main()
