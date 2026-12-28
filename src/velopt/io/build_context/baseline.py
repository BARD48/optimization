"""The usual way: no patterns, so the builder gets the folder as it is."""

from __future__ import annotations

import os

from velopt.io.build_context.optimized import ContextReport


def whole_folder(root: str | os.PathLike[str]) -> ContextReport:
    """Everything below ``root``. Nothing is excluded or checked."""
    files: dict[str, int] = {}
    waiting = [("", os.fspath(root))]
    while waiting:
        prefix, folder = waiting.pop()
        with os.scandir(folder) as entries:
            for entry in entries:
                if entry.is_dir(follow_symlinks=False):
                    waiting.append((f"{prefix}{entry.name}/", entry.path))
                else:
                    files[prefix + entry.name] = entry.stat(follow_symlinks=False).st_size
    return ContextReport(files=files, excluded={})
