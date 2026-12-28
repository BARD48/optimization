"""One object for equal strings, for as long as the pool lives.

A parser makes a new string for every cell it reads, so a column with twenty different values and
a million rows holds a million strings. A pool gives back the first equal one it saw.

``sys.intern`` does the same for the whole process: its table has no bound, anything can fill it,
and in some Python versions what is in it stays until the process ends. A pool belongs to one
load or one container and goes away with it.
"""

from __future__ import annotations

import threading
from typing import Any, TypeVar

T = TypeVar("T", str, bytes)


class StringPool:
    """Remembers up to ``max_entries`` different values.

    When the table is full, values it does not know come back as they are: the result is still
    right, only not shared. The first values win, so size the table for the values that repeat.

    Safe to use from several threads.
    """

    def __init__(self, max_entries: int = 65536) -> None:
        if max_entries < 1:
            raise ValueError("max_entries must be at least 1")
        self._max_entries = max_entries
        # Apart, because comparing "a" with b"a" is an error in processes run with -bb.
        self._tables: dict[type, dict[Any, Any]] = {str: {}, bytes: {}}
        self._lock = threading.Lock()

    def __len__(self) -> int:
        return sum(map(len, self._tables.values()))

    def share(self, value: T) -> T:
        """Return the pool's object that equals ``value``; ``value`` itself if it is new.

        Only exact ``str`` and ``bytes``: sharing an object that can change, or an instance of a
        subclass with attributes of its own, would connect what is unconnected. Anything else is
        a ``TypeError``.
        """
        table = self._tables.get(type(value))
        if table is None:
            raise TypeError(f"only str and bytes can be shared, not {type(value).__name__}")
        found = table.get(value)
        if found is not None:
            return found
        with self._lock:
            if len(self) >= self._max_entries:
                return table.get(value, value)
            return table.setdefault(value, value)
