"""A work queue in which an entry moves to the front class as soon as somebody waits for it.

Bulk work fills the queue: thousands of previews, summaries or index entries. Then a person opens
one of these pages. The usual queue sees that the key is there already and ignores the request, so
the person waits behind all the bulk. Here the second request moves the entry forward.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Hashable
from typing import Generic, Literal, TypeVar

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class PromotingQueue(Generic[K, V]):
    """Unique entries by key in two classes: awaited ones first, then bulk, each in order.

    An entry that was popped counts as running until :meth:`done`, and is not queued again
    meanwhile, so work on one key never happens twice at a time or for two requests made together.
    All methods are O(1). Not thread-safe: use it from one event loop, or under a lock.
    """

    def __init__(self) -> None:
        self._awaited: OrderedDict[K, V] = OrderedDict()
        self._bulk: OrderedDict[K, V] = OrderedDict()
        self._running: set[K] = set()

    def __len__(self) -> int:
        """Entries that wait, without the running ones."""
        return len(self._awaited) + len(self._bulk)

    def add(
        self, key: K, item: V, *, awaited: bool = False
    ) -> Literal["added", "promoted", "waiting", "running"]:
        """Ask for the work on ``key`` and learn what came of it.

        ``added``: a new entry, at the end of its class. ``promoted``: it was among the bulk and is
        now the last of the awaited. ``waiting`` and ``running``: nothing changed. An entry keeps
        the item it was first added with. A request without ``awaited`` never moves an entry back.
        """
        if key in self._running:
            return "running"
        if key in self._awaited:
            return "waiting"
        if key in self._bulk:
            if not awaited:
                return "waiting"
            self._awaited[key] = self._bulk.pop(key)
            return "promoted"
        (self._awaited if awaited else self._bulk)[key] = item
        return "added"

    def pop(self) -> tuple[K, V]:
        """Take the next entry to work on. Raises ``IndexError`` if none waits."""
        entries = self._awaited or self._bulk
        if not entries:
            raise IndexError("pop from an empty queue")
        key, item = entries.popitem(last=False)
        self._running.add(key)
        return key, item

    def done(self, key: K) -> None:
        """The work on ``key`` has ended, well or not. From now on it may be added again."""
        if key not in self._running:
            raise ValueError(f"{key!r} is not running")
        self._running.remove(key)
