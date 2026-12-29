"""The usual way: the tool walks the tree through the slow boundary, file by file."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from fnmatch import fnmatchcase
from typing import Protocol


class RemoteTree(Protocol):
    """A tree where each of these calls is one round trip."""

    def listdir(self, path: str) -> Sequence[tuple[str, bool]]:
        """Names in the folder, each with whether it is a folder. ``""`` is the top."""
        ...

    def read(self, path: str) -> bytes: ...


def read_tree(tree: RemoteTree, exclude: Sequence[str] = ()) -> Iterator[tuple[str, bytes]]:
    """Every file that no pattern matches, as ``(path, content)``. Excluded folders are not
    entered. The patterns mean what they mean to the optimized variant.
    """
    pending = [""]
    while pending:
        folder = pending.pop()
        for name, is_folder in tree.listdir(folder):
            if any(
                (is_folder or not p.endswith("/")) and fnmatchcase(name, p.removesuffix("/"))
                for p in exclude
            ):
                continue
            path = f"{folder}/{name}" if folder else name
            if is_folder:
                pending.append(path)
            else:
                yield path, tree.read(path)
