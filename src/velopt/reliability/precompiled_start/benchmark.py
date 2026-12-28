"""Start a program from a folder that was built elsewhere, and count what it compiles first."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any

from velopt.bench import Suite, Variant
from velopt.reliability.precompiled_start import baseline, optimized

#: Counts the sources that are compiled while a package is imported. Written bytecode would not
#: survive in a fresh environment, so the program does not write any (-B).
_PROGRAM = """
import sys
from importlib.machinery import SourceFileLoader
compiled = 0
plain = SourceFileLoader.source_to_code
def counted(self, *arguments, **options):
    global compiled
    compiled += 1
    return plain(self, *arguments, **options)
SourceFileLoader.source_to_code = counted
sys.path.insert(0, sys.argv[1])
import package
print(package.total(), compiled)
"""


@dataclass(frozen=True)
class Size:
    modules: int
    functions: int


@dataclass(frozen=True)
class Started:
    total: int
    compiled: int


def write_package(folder: Path, modules: int, functions: int) -> None:
    """A package whose first module imports all the others."""
    place = folder / "package"
    place.mkdir()
    body = "".join(
        f"def f{n}(a, b={n}):\n    if a > b:\n        return [a * i for i in range(b)]\n"
        f"    return {{'a': a, 'b': b, 'sum': a + b}}\n\n"
        for n in range(functions)
    )
    names = [f"module_{number}" for number in range(modules)]
    for number, name in enumerate(names):
        (place / f"{name}.py").write_text(
            f"{body}def value():\n    return {number}\n", "utf-8", newline="\n"
        )
    calls = " + ".join(f"{name}.value()" for name in names)
    (place / "__init__.py").write_text(
        f"from . import {', '.join(names)}\n\ndef total():\n    return {calls}\n",
        "utf-8",
        newline="\n",
    )


def ship(folder: Path) -> None:
    """Give all sources one fixed time, as tools do that build the same image twice."""
    for source in folder.rglob("*.py"):
        os.utime(source, (1_000_000_000, 1_000_000_000))


def start(folder: Path) -> Started:
    """A new interpreter that imports the package."""
    command = [sys.executable, "-I", "-S", "-B", "-c", _PROGRAM, str(folder)]
    done = subprocess.run(command, capture_output=True, text=True, check=True, timeout=60)
    return Started(*map(int, done.stdout.split()))


def _build(
    compile_all: Callable[[Path], Any],
) -> Callable[[Size], tempfile.TemporaryDirectory[str]]:
    def setup(size: Size) -> tempfile.TemporaryDirectory[str]:
        root = tempfile.TemporaryDirectory()
        write_package(Path(root.name), size.modules, size.functions)
        compile_all(Path(root.name))
        ship(Path(root.name))
        return root

    return setup


def _variant(name: str, compile_all: Callable[[Path], Any]) -> Variant:
    return Variant(
        name,
        lambda root: start(Path(root.name)),
        setup=_build(compile_all),
        teardown=lambda root: root.cleanup(),
    )


SUITE = Suite(
    technique="reliability.precompiled_start",
    variants=(
        _variant("compared by time", baseline.compile_tree),
        _variant("checked hash", optimized.compile_tree),
        _variant("unchecked hash", partial(optimized.compile_tree, checked=False)),
    ),
    datasets={
        "small": lambda: Size(10, 10),
        "medium": lambda: Size(60, 30),
        "large": lambda: Size(200, 40),
    },
    equivalent=lambda expected, result: expected.total == result.total,
    observe=lambda started: {"compiled_at_start": started.compiled},
    notes="building is not timed; each run is one start of a new interpreter",
)
