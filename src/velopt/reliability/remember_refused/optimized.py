"""A memory of items that will be refused again if they are tried again.

A file that is too large today is too large tomorrow, unless the file or the limit changes. So a
refusal is kept together with the version of the item and the policy it was judged by. A failure
that may pass by itself, such as a lost connection, is never kept.
"""

from __future__ import annotations

import contextlib
import json
import os
import tempfile
import threading
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TypeVar

T = TypeVar("T")

_LONGEST_REASON = 200


class Refused(Exception):
    """Raised by the work when trying again cannot help: too large, unsupported, not allowed."""

    def __init__(self, reason: str, *, remembered: bool = False) -> None:
        super().__init__(reason)
        self.reason = reason
        #: ``True`` when the item was not tried this time.
        self.remembered = remembered


class RefusalMemory:
    """Refusals in a JSON file, at most ``max_items`` of them.

    ``policy`` describes everything a refusal depends on besides the item: limits, supported types,
    the version of a parser. When it differs from the one in the file, the file's refusals are void.
    A missing or damaged file means an empty memory: at worst, items are tried once more.

    Changes are written by :meth:`save`, or at the end of a ``with`` block. Thread-safe. When
    several processes share a file, the last one to save wins and what the others added is found
    anew.
    """

    def __init__(
        self,
        path: str | os.PathLike[str],
        policy: Mapping[str, object],
        *,
        max_items: int = 100_000,
    ) -> None:
        if max_items < 1:
            raise ValueError("max_items must be at least 1")
        self._path, self._max_items = Path(path), max_items
        self._policy = json.dumps(policy, sort_keys=True)
        self._lock, self._saving = threading.Lock(), threading.Lock()
        self._items = self._load()  # item -> (version, reason), longest unused first
        self._changed = False

    def __len__(self) -> int:
        return len(self._items)

    def reason(self, item: str, version: str) -> str | None:
        """Why this version of the item was refused, or ``None`` if it should be tried."""
        with self._lock:
            known = self._items.get(item)
            if known is None or known[0] != version:
                return None
            self._items[item] = self._items.pop(item)  # used last, dropped last
            return known[1]

    def remember(self, item: str, version: str, reason: str) -> None:
        """Keep a refusal that is final for this version. Replaces that of an older version."""
        with self._lock:
            self._items.pop(item, None)
            self._items[item] = (version, reason[:_LONGEST_REASON])
            while len(self._items) > self._max_items:
                del self._items[next(iter(self._items))]
            self._changed = True

    def attempt(self, item: str, version: str, work: Callable[[], T]) -> T:
        """Do the work unless it is known to be refused.

        Raises :class:`Refused` without calling ``work`` when this version was refused before, and
        remembers a :class:`Refused` that ``work`` raises. All other errors pass through and are not
        remembered.
        """
        known = self.reason(item, version)
        if known is not None:
            raise Refused(known, remembered=True)
        try:
            return work()
        except Refused as refusal:
            self.remember(item, version, refusal.reason)
            raise

    def save(self) -> None:
        """Write the memory if it changed. The file is replaced as a whole or not at all."""
        with self._saving:  # so that an older state never overwrites a newer one
            with self._lock:
                if not self._changed:
                    return
                text = json.dumps({"policy": self._policy, "items": self._items})
                self._changed = False
            try:
                self._write(text)
            except BaseException:
                self._changed = True
                raise

    def __enter__(self) -> RefusalMemory:
        return self

    def __exit__(self, *exc: object) -> None:
        self.save()

    def _load(self) -> dict[str, tuple[str, str]]:
        try:
            stored = json.loads(self._path.read_text("utf-8"))
            if stored["policy"] != self._policy:
                return {}
            items = {
                item: (str(version), str(reason))
                for item, (version, reason) in stored["items"].items()
            }
        except (OSError, ValueError, LookupError, TypeError, AttributeError, RecursionError):
            return {}
        return dict(list(items.items())[-self._max_items :])

    def _write(self, text: str) -> None:
        handle, temporary = tempfile.mkstemp(dir=self._path.parent, prefix=self._path.name)
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as file:
                file.write(text)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary, self._path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(temporary)
            raise
