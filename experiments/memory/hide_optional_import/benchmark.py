"""A made-up library that loads a made-up heavy package if it finds one.

Both are written to a temporary folder. The library adds numbers either way; the package only
offers another way to do it. After each run both are unloaded, so that the next one starts anew.
"""

from __future__ import annotations

import importlib
import shutil
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from experiments.memory.hide_optional_import import baseline, optimized
from velopt.bench import Suite, Variant

LIBRARY, HEAVY = "velopt_demo_library", "velopt_demo_heavy"

_LIBRARY_CODE = f"""
try:
    import {HEAVY} as heavy
except ImportError:
    heavy = None

def total(numbers):
    return heavy.total(numbers) if heavy else sum(numbers)
"""
_PART_CODE = """
TABLE = {number: str(number) for number in range(%d)}

def total(numbers):
    return sum(numbers)
"""


@dataclass(frozen=True)
class Outcome:
    totals: list[int]
    modules_loaded: int


def write_packages(folder: Path, parts: int, entries: int) -> None:
    """The library, and a package of ``parts`` modules that each build a table."""
    (folder / f"{LIBRARY}.py").write_text(_LIBRARY_CODE, encoding="utf-8")
    package = folder / HEAVY
    package.mkdir()
    for number in range(parts):
        (package / f"part{number}.py").write_text(_PART_CODE % entries, encoding="utf-8")
    imports = "".join(f"from {HEAVY}.part{number} import total\n" for number in range(parts))
    (package / "__init__.py").write_text(imports, encoding="utf-8")


def unload() -> int:
    """Forget the made-up modules. Returns how many there were."""
    ours = [name for name in sys.modules if name.partition(".")[0] in (LIBRARY, HEAVY)]
    for name in ours:
        del sys.modules[name]
    return len(ours)


def _setup(size: tuple[int, int]) -> str:
    folder = tempfile.mkdtemp()
    write_packages(Path(folder), *size)
    sys.path.insert(0, folder)
    importlib.invalidate_caches()
    return folder


def _teardown(folder: str) -> None:
    unload()
    sys.path.remove(folder)
    sys.path_importer_cache.pop(folder, None)
    shutil.rmtree(folder)


def _used(load: Callable[[], object]) -> Callable[[str], Outcome]:
    def run(folder: str) -> Outcome:
        try:
            library = load()
            totals = [library.total(range(n)) for n in range(20)]  # type: ignore[attr-defined]
        finally:
            loaded = unload()
        return Outcome(totals, loaded)

    return run


def _hidden() -> object:
    with optimized.hidden_imports(HEAVY):
        return importlib.import_module(LIBRARY)


SUITE = Suite(
    technique="memory.hide_optional_import",
    variants=(
        Variant("load what is there", _used(lambda: baseline.load(LIBRARY)), _setup, _teardown),
        Variant("hide the package", _used(_hidden), _setup, _teardown),
    ),
    datasets={
        "small": lambda: (3, 5_000),
        "medium": lambda: (10, 20_000),
        "large": lambda: (20, 50_000),
    },
    equivalent=lambda expected, result: expected.totals == result.totals,
    observe=lambda result: {"modules_loaded": result.modules_loaded},
    notes="the packages are made up: this shows the mechanism, not what a real one costs",
)
