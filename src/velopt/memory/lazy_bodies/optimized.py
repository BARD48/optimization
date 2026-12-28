"""An index of files that holds their metadata, and opens a file only when its body is read."""

from __future__ import annotations

import os
import threading
from collections import OrderedDict
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path


class BodyChanged(RuntimeError):
    """The file is no longer what the index describes: changed or removed. Index it again."""


@dataclass(frozen=True, slots=True)
class BodyInfo:
    """What a listing shows about one file."""

    name: str
    size: int
    modified_ns: int


class LazyBodies:
    """The files of ``folder`` that match ``pattern``, by their path relative to it.

    The index is made once, from the folder's metadata; no file is opened for it. ``read`` opens
    one file and compares size and modification time with the index, so that a listing and a body
    never come from two versions without anybody noticing. Bodies read lately are kept, at most
    ``max_cached_bytes`` altogether; a larger body is returned but not kept.

    Safe to use from several threads.
    """

    def __init__(
        self,
        folder: str | os.PathLike[str],
        pattern: str = "*",
        *,
        max_cached_bytes: int = 8 << 20,
    ) -> None:
        if max_cached_bytes < 0:
            raise ValueError("max_cached_bytes must not be negative")
        self._folder = Path(folder)
        if not self._folder.is_dir():
            raise NotADirectoryError(f"{self._folder} is not a folder")
        self._index: dict[str, BodyInfo] = {}
        for path in sorted(self._folder.glob(pattern)):
            if path.is_file():
                name = path.relative_to(self._folder).as_posix()
                facts = path.stat()
                self._index[name] = BodyInfo(name, facts.st_size, facts.st_mtime_ns)
        self._max_cached_bytes = max_cached_bytes
        self._cache: OrderedDict[str, bytes] = OrderedDict()
        self._cached_bytes = 0
        self._lock = threading.Lock()

    def __iter__(self) -> Iterator[BodyInfo]:
        """The metadata of all files, by name. Opens nothing."""
        return iter(self._index.values())

    def __len__(self) -> int:
        return len(self._index)

    def __contains__(self, name: object) -> bool:
        return name in self._index

    @property
    def cached_bytes(self) -> int:
        """Size of the bodies kept at the moment."""
        return self._cached_bytes

    def info(self, name: str) -> BodyInfo:
        """The metadata of one file; ``KeyError`` if it is not in the index."""
        return self._index[name]

    def read(self, name: str) -> bytes:
        """Return a body: ``KeyError`` for an unknown name, :class:`BodyChanged` for a new version.

        Only names from the index are read, so a name from outside cannot lead out of the folder.
        """
        info = self._index[name]
        path = self._folder / name
        with self._lock:
            body = self._cache.get(name)
            if body is not None:
                self._cache.move_to_end(name)
        try:
            if body is None:
                body = path.read_bytes()
            facts = path.stat()  # after reading, to notice a change during it as well
        except FileNotFoundError:
            self._forget(name)
            raise BodyChanged(f"{name} was removed after it was indexed") from None
        if (facts.st_size, facts.st_mtime_ns, len(body)) != (
            info.size,
            info.modified_ns,
            info.size,
        ):
            self._forget(name)
            raise BodyChanged(f"{name} was changed after it was indexed")
        self._keep(name, body)
        return body

    def _keep(self, name: str, body: bytes) -> None:
        with self._lock:
            if name in self._cache or len(body) > self._max_cached_bytes:
                return
            self._cache[name] = body
            self._cached_bytes += len(body)
            while self._cached_bytes > self._max_cached_bytes:
                self._cached_bytes -= len(self._cache.popitem(last=False)[1])

    def _forget(self, name: str) -> None:
        with self._lock:
            self._cached_bytes -= len(self._cache.pop(name, b""))
