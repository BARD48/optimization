"""The usual way: read every file into a dictionary, then list and look up there."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

from velopt.memory.lazy_bodies.optimized import BodyInfo


class FullBodies:
    """The same interface with every body in memory from the start."""

    def __init__(self, folder: str | os.PathLike[str], pattern: str = "*") -> None:
        root = Path(folder)
        self._items: dict[str, tuple[BodyInfo, bytes]] = {}
        for path in sorted(root.glob(pattern)):
            if path.is_file():
                name, facts = path.relative_to(root).as_posix(), path.stat()
                info = BodyInfo(name, facts.st_size, facts.st_mtime_ns)
                self._items[name] = info, path.read_bytes()

    def __iter__(self) -> Iterator[BodyInfo]:
        return (info for info, _ in self._items.values())

    def __len__(self) -> int:
        return len(self._items)

    def read(self, name: str) -> bytes:
        return self._items[name][1]
