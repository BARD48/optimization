"""The usual way: a complete copy for each variant."""

from __future__ import annotations

import os
import shutil
from collections.abc import Iterable

from velopt.io.link_unchanged.optimized import CloneReport


def copy_tree(
    source: str | os.PathLike[str], target: str | os.PathLike[str], *, edited: Iterable[str] = ()
) -> CloneReport:
    """Copy every file. ``edited`` makes no difference, because all of them may be edited."""
    report = CloneReport()

    def copy(old: str, new: str) -> str:
        shutil.copy2(old, new)
        report.copied += 1
        report.copied_bytes += os.path.getsize(new)
        return new

    shutil.copytree(source, target, symlinks=True, copy_function=copy)
    return report
