"""Variants of a folder with a few big files and one small file that is different in each."""

from __future__ import annotations

import filecmp
import itertools
import os
import random
import shutil
import tempfile
import weakref
from collections.abc import Callable
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.io.link_unchanged.baseline import copy_tree
from velopt.io.link_unchanged.optimized import CloneReport, clone_tree, replace_file

SETTINGS = "settings/run.json"


class Workspace:
    """A temporary folder with a source to clone, deleted together with this object."""

    def __init__(self, files: int, size: int) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="velopt-clone-"))
        self.remove = weakref.finalize(self, shutil.rmtree, self.root, ignore_errors=True)
        self.source = self.root / "source"
        self.names = itertools.count()
        (self.source / "data").mkdir(parents=True)
        (self.source / "settings").mkdir()
        (self.source / SETTINGS).write_bytes(b'{"variant": 0}')
        block = random.Random(size).randbytes(size)
        for number in range(files):
            (self.source / "data" / f"part-{number}.bin").write_bytes(block)


class Clone:
    """One variant that was made. It is deleted when nobody holds this object any more."""

    def __init__(self, path: Path, report: CloneReport) -> None:
        self.path, self.report = path, report
        self.remove = weakref.finalize(self, shutil.rmtree, path, ignore_errors=True)


def _through(make: Callable[..., CloneReport]) -> Callable[[Workspace], Clone]:
    def run(workspace: Workspace) -> Clone:
        target = workspace.root / f"clone-{next(workspace.names)}"
        report = make(workspace.source, target, edited=["settings"])
        clone = Clone(target, report)
        replace_file(target / SETTINGS, b'{"variant": 1}')
        return clone

    return run


def same_files(expected: Clone, result: Clone) -> bool:
    """Both folders hold the same files with the same bytes."""

    def names(folder: Path) -> list[str]:
        return sorted(
            os.path.relpath(os.path.join(at, name), folder)
            for at, _, files in os.walk(folder)
            for name in files
        )

    chosen = names(expected.path)
    if chosen != names(result.path):
        return False
    _, different, failed = filecmp.cmpfiles(expected.path, result.path, chosen, shallow=False)
    return not different and not failed


SUITE = Suite(
    technique="io.link_unchanged",
    variants=(
        Variant("copy everything", _through(copy_tree)),
        Variant("link what stays", _through(clone_tree)),
    ),
    datasets={
        "small": lambda: Workspace(files=4, size=1 << 20),
        "medium": lambda: Workspace(files=8, size=4 << 20),
        "large": lambda: Workspace(files=12, size=10 << 20),
    },
    equivalent=same_files,
    observe=lambda clone: {
        "bytes_written": clone.report.copied_bytes,
        "bytes_shared": clone.report.linked_bytes,
    },
    notes="a run makes a clone, changes its settings and deletes it again",
)
