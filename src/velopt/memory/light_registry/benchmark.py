"""Fill a registry, list all names and use one plugin."""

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
from velopt.memory.light_registry import baseline, optimized


@dataclass(frozen=True)
class Shape:
    """How many plugins there are, and how much each one builds when it is loaded."""

    plugins: int
    entries: int


@dataclass(frozen=True)
class Installed:
    folder: Path
    plugins: list[optimized.Plugin]


def _install(shape: Shape) -> Installed:
    folder = Path(tempfile.mkdtemp(prefix="velopt_"))
    plugins = []
    for n in range(shape.plugins):
        module = f"{folder.name}_plugin{n}"
        (folder / f"{module}.py").write_text(
            f"TABLE = [[n, str(n)] for n in range({shape.entries})]\n"
            f"class Step:\n    def run(self, value):\n        return value + len(TABLE) + {n}\n"
        )
        plugins.append(optimized.Plugin(f"step-{n}", f"{module}:Step", f"adds {n}"))
    sys.path.insert(0, str(folder))
    importlib.invalidate_caches()
    return Installed(folder, plugins)


def _modules(installed: Installed) -> list[str]:
    return [plugin.target.partition(":")[0] for plugin in installed.plugins]


def _forget(installed: Installed) -> None:
    for name in _modules(installed):
        sys.modules.pop(name, None)


def _use(registry: Callable[..., Any]) -> Callable[[Installed], dict[str, Any]]:
    def run(installed: Installed) -> dict[str, Any]:
        _forget(installed)
        steps = registry(*installed.plugins)
        listing = [(plugin.name, plugin.description) for plugin in steps]
        answer = steps.load("step-1")().run(5)
        loaded = sum(name in sys.modules for name in _modules(installed))
        return {"listing": listing, "answer": answer, "loaded": loaded}

    return run


def _remove(installed: Installed) -> None:
    _forget(installed)
    sys.path.remove(str(installed.folder))
    shutil.rmtree(installed.folder)


def _same(expected: dict[str, Any], result: dict[str, Any]) -> bool:
    return all(expected[key] == result[key] for key in ("listing", "answer"))


SUITE = Suite(
    technique="memory.light_registry",
    variants=(
        Variant("registry of classes", _use(baseline.EagerRegistry), _install, _remove),
        Variant("registry of references", _use(optimized.Registry), _install, _remove),
    ),
    datasets={
        "small": lambda: Shape(5, 500),
        "medium": lambda: Shape(10, 5000),
        "large": lambda: Shape(20, 20_000),
    },
    equivalent=_same,
    observe=lambda result: {"plugins_loaded": result["loaded"]},
    notes="the plugins are generated files; each run lists all of them and uses one",
)
