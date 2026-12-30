"""A small library that takes a heavy package when it can get one."""

from __future__ import annotations

import importlib
import sys
import tempfile
from pathlib import Path

from experiments.memory.hide_optional_import import AlreadyLoaded, hidden_imports
from experiments.memory.hide_optional_import.benchmark import (
    HEAVY,
    LIBRARY,
    unload,
    write_packages,
)


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        write_packages(Path(folder), parts=3, entries=1000)
        sys.path.insert(0, folder)
        importlib.invalidate_caches()
        try:
            with hidden_imports(HEAVY):
                library = importlib.import_module(LIBRARY)
            print("hidden:  total", library.total([1, 2, 3]), "| heavy part:", library.heavy)
            print("modules loaded:", unload())

            library = importlib.import_module(LIBRARY)
            print("usual:   total", library.total([1, 2, 3]), "| heavy part:", bool(library.heavy))
            try:
                with hidden_imports(HEAVY):
                    print("not reached")
            except AlreadyLoaded as error:
                print("too late:", error)
            print("modules loaded:", unload())
        finally:
            sys.path.remove(folder)


if __name__ == "__main__":
    main()
