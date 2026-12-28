"""Start a small program that names several libraries and needs one of them."""

from __future__ import annotations

import importlib
import shutil
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from velopt.bench import Suite, Variant


@dataclass(frozen=True)
class Shape:
    """How many libraries there are, and how much each one builds when it is loaded."""

    libraries: int
    entries: int


@dataclass(frozen=True)
class Program:
    folder: Path
    main: str
    libraries: list[str]


def _write(loader: str) -> Callable[[Shape], Program]:
    """Write the libraries and the program, which loads them with ``loader``, to a new folder."""

    def setup(shape: Shape) -> Program:
        folder = Path(tempfile.mkdtemp(prefix="velopt_"))
        libraries = [f"{folder.name}_library{n}" for n in range(shape.libraries)]
        for name in libraries:
            (folder / f"{name}.py").write_text(
                f"TABLE = [[n, str(n)] for n in range({shape.entries})]\n"
                "def total():\n    return sum(n for n, _ in TABLE)\n"
            )
        module, function = loader.split(":")
        lines = [f"from velopt.memory.lazy_import.{module} import {function} as load"]
        lines += [f"library{n} = load({name!r})" for n, name in enumerate(libraries)]
        lines += ["def answer():", "    return library0.total()"]
        main = f"{folder.name}_main"
        (folder / f"{main}.py").write_text("\n".join(lines))
        sys.path.insert(0, str(folder))
        importlib.invalidate_caches()
        return Program(folder, main, libraries)

    return setup


def _forget(program: Program) -> None:
    for name in (program.main, *program.libraries):
        sys.modules.pop(name, None)


def _start(program: Program) -> dict[str, Any]:
    _forget(program)
    answer = importlib.import_module(program.main).answer()
    return {"answer": answer, "loaded": sum(name in sys.modules for name in program.libraries)}


def _remove(program: Program) -> None:
    _forget(program)
    sys.path.remove(str(program.folder))
    shutil.rmtree(program.folder)


SUITE = Suite(
    technique="memory.lazy_import",
    variants=(
        Variant("import at the top", _start, _write("baseline:import_now"), _remove),
        Variant("lazy import", _start, _write("optimized:lazy_import"), _remove),
    ),
    datasets={
        "small": lambda: Shape(5, 500),
        "medium": lambda: Shape(10, 5000),
        "large": lambda: Shape(20, 20_000),
    },
    equivalent=lambda expected, result: expected["answer"] == result["answer"],
    observe=lambda result: {"libraries_loaded": result["loaded"]},
    notes="the libraries are generated files; the program needs one of them",
)
