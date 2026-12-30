"""A project folder with sources, history, an environment and caches."""

from __future__ import annotations

import random
import shutil
import tempfile
import weakref
from collections.abc import Callable
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.io.build_context.baseline import whole_folder
from velopt.io.build_context.optimized import ContextReport, context_report

IGNORE = """\
# environments, history, caches
.venv
.git
**/__pycache__
**/*.log
# test data, except for the small set that the build checks itself with
data/*
!data/small
# secrets
.env*
!.env.example
"""


class Project:
    """A made-up project in a temporary folder, deleted together with this object."""

    def __init__(self, modules: int, seed: int = 1) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="velopt-context-"))
        self.remove = weakref.finalize(self, shutil.rmtree, self.root, ignore_errors=True)
        pick = random.Random(seed)
        #: What the build needs.
        self.needed = ["requirements.txt", "data/small/check.csv"]
        self.needed += [f"src/app/module_{number}.py" for number in range(modules)]
        for path in self.needed:
            self._write(path, pick.randint(200, 2_000))
        for number in range(modules):
            self._write(f"src/app/__pycache__/module_{number}.pyc", pick.randint(500, 4_000))
            self._write(f".git/objects/{number % 16:02x}/{number}", pick.randint(100, 9_000))
        for number in range(4 * modules):
            package = f".venv/lib/package_{number % 12}"
            self._write(f"{package}/file_{number}.py", pick.randint(500, 9_000))
        for path in (".env", ".env.example", "data/full/all.csv", "server.log"):
            self._write(path, 30_000 if path.startswith("data") else 60)

    def _write(self, path: str, size: int) -> None:
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b"x" * size)


def _with_patterns(project: Project) -> ContextReport:
    return context_report(project.root, IGNORE, required=project.needed)


def nothing_needed_is_missing(expected: ContextReport, result: ContextReport) -> bool:
    """What the second one sends is a part of the first, and holds all the build needs."""
    return not result.missing and result.files.items() <= expected.files.items()


def _project(modules: int) -> Callable[[], Project]:
    return lambda: Project(modules)


SUITE = Suite(
    technique="io.build_context",
    variants=(
        Variant("the whole folder", lambda project: whole_folder(project.root)),
        Variant("with patterns", _with_patterns),
    ),
    datasets={"small": _project(15), "medium": _project(80), "large": _project(250)},
    equivalent=nothing_needed_is_missing,
    observe=lambda report: {"files_sent": len(report.files), "bytes_sent": report.total_bytes},
    time_is_secondary=True,
    notes="the time is for finding out what is sent; sending it comes on top",
)
