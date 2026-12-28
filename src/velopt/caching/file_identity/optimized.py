"""Parse a file once, and again only when it was changed or replaced.

Asking the system for a file's size, time and number is far cheaper than reading and parsing it.
Together they tell whether it is still the file that was parsed.
"""

from __future__ import annotations

import functools
import os
import threading
from collections import OrderedDict
from collections.abc import Callable
from typing import Generic, TypeVar

T = TypeVar("T")

_Path = str | os.PathLike[str]
_Identity = tuple[int, int, int, int]


class FileKeepsChanging(OSError):
    """The file was changed during each attempt to read it."""


def _identity(path: str) -> _Identity:
    facts = os.stat(path)  # follows links, so a link that points elsewhere now is noticed
    return facts.st_size, facts.st_mtime_ns, facts.st_ino, facts.st_dev


class _CachedByFile(Generic[T]):
    def __init__(self, parse: Callable[[str], T], max_entries: int, attempts: int) -> None:
        self._parse = parse
        self._max_entries = max_entries
        self._attempts = attempts
        self._lock = threading.RLock()
        self._entries: OrderedDict[str, tuple[_Identity, T]] = OrderedDict()
        functools.update_wrapper(self, parse)

    def __call__(self, path: _Path) -> T:
        """What ``parse`` made of the file as it is now."""
        place = os.path.abspath(path)
        before = _identity(place)
        with self._lock:
            entry = self._entries.get(place)
            if entry is not None and entry[0] == before:
                self._entries.move_to_end(place)
                return entry[1]
        for _ in range(self._attempts):
            try:
                value = self._parse(place)
            except Exception:
                # Half of an old and half of a new file may be nonsense. Only an error of a file
                # that stood still is an error of the file.
                after = _identity(place)
                if after == before:
                    raise
            else:
                after = _identity(place)
                if after == before:
                    self._store(place, before, value)
                    return value
            before = after
        raise FileKeepsChanging(f"{place} changed during {self._attempts} attempts to read it")

    def forget(self, path: _Path | None = None) -> None:
        """Forget one file, or all of them."""
        with self._lock:
            if path is None:
                self._entries.clear()
            else:
                self._entries.pop(os.path.abspath(path), None)

    def __len__(self) -> int:
        return len(self._entries)

    def _store(self, place: str, identity: _Identity, value: T) -> None:
        with self._lock:
            self._entries[place] = (identity, value)  # one entry per path: the old one is gone
            self._entries.move_to_end(place)
            if len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)


def cached_by_file(
    parse: Callable[[str], T], *, max_entries: int = 128, attempts: int = 3
) -> _CachedByFile[T]:
    """Wrap ``parse(path)`` so that it runs only for files that are new or have changed.

    A file is the same if its size, time of modification (in nanoseconds), number and device are.
    They are read before and after parsing; if they differ, the file is parsed again, up to
    ``attempts`` times, then :class:`FileKeepsChanging` is raised. Errors, such as a missing file or
    a syntax error in it, reach the caller and are not remembered. The least recently used file is
    forgotten when there are more than ``max_entries``.

    The result has two more methods, ``forget(path)`` and ``forget()``. Thread-safe; two threads
    that ask for a new file at the same time both parse it.
    """
    if max_entries < 1 or attempts < 1:
        raise ValueError("max_entries and attempts must be at least 1")
    return _CachedByFile(parse, max_entries, attempts)
