"""Range queries over partitions of very different sizes, with a structure that fits each size.

A handful of entries is quickest looked through. Some thousands are best in one sorted list. In a
very long list each insertion moves half of it, so there the list is cut into chunks. A partition
changes its structure when it has clearly outgrown it.
"""

from __future__ import annotations

import threading
from bisect import bisect_left, bisect_right, insort
from collections.abc import Hashable, Iterable, Iterator
from typing import Any, Protocol

Entry = tuple[Any, Any]  # key, identity


class _Tier(Protocol):
    name: str

    def add(self, entry: Entry) -> bool: ...
    def remove(self, entry: Entry) -> bool: ...
    def between(self, low: Any, high: Any) -> list[Entry]: ...
    def __iter__(self) -> Iterator[Entry]: ...


class _Scanned:
    name = "scan"

    def __init__(self, entries: Iterable[Entry]) -> None:
        self._entries = list(entries)

    def add(self, entry: Entry) -> bool:
        if entry in self._entries:
            return False
        self._entries.append(entry)
        return True

    def remove(self, entry: Entry) -> bool:
        if entry not in self._entries:
            return False
        self._entries.remove(entry)
        return True

    def between(self, low: Any, high: Any) -> list[Entry]:
        return sorted([entry for entry in self._entries if low <= entry[0] < high])

    def __iter__(self) -> Iterator[Entry]:
        return iter(sorted(self._entries))


class _Sorted:
    name = "sorted"

    def __init__(self, entries: Iterable[Entry]) -> None:
        self._entries = list(entries)

    def add(self, entry: Entry) -> bool:
        at = bisect_left(self._entries, entry)
        if at < len(self._entries) and self._entries[at] == entry:
            return False
        self._entries.insert(at, entry)
        return True

    def remove(self, entry: Entry) -> bool:
        at = bisect_left(self._entries, entry)
        if at == len(self._entries) or self._entries[at] != entry:
            return False
        del self._entries[at]
        return True

    def between(self, low: Any, high: Any) -> list[Entry]:
        # The tuple (low,) stands before every (low, identity).
        return self._entries[
            bisect_left(self._entries, (low,)) : bisect_left(self._entries, (high,))
        ]

    def __iter__(self) -> Iterator[Entry]:
        return iter(self._entries)


class _Chunked:
    name = "chunks"
    _LONGEST = 1024

    def __init__(self, entries: Iterable[Entry]) -> None:
        ordered = list(entries)
        half = self._LONGEST // 2
        self._chunks = [ordered[at : at + half] for at in range(0, len(ordered), half)] or [[]]
        self._firsts = [chunk[0] for chunk in self._chunks[1:]]  # of every chunk but the first

    def add(self, entry: Entry) -> bool:
        number = bisect_right(self._firsts, entry)
        chunk = self._chunks[number]
        at = bisect_left(chunk, entry)
        if at < len(chunk) and chunk[at] == entry:
            return False
        insort(chunk, entry)
        if len(chunk) > self._LONGEST:
            middle = len(chunk) // 2
            self._chunks.insert(number + 1, chunk[middle:])
            self._firsts.insert(number, chunk[middle])
            del chunk[middle:]
        return True

    def remove(self, entry: Entry) -> bool:
        number = bisect_right(self._firsts, entry)
        chunk = self._chunks[number]
        at = bisect_left(chunk, entry)
        if at == len(chunk) or chunk[at] != entry:
            return False
        del chunk[at]
        if not chunk and self._firsts:
            del self._chunks[number]
            del self._firsts[max(0, number - 1)]
        return True

    def between(self, low: Any, high: Any) -> list[Entry]:
        found: list[Entry] = []
        number = bisect_right(self._firsts, (low,))
        while number < len(self._chunks):
            chunk = self._chunks[number]
            if chunk and not chunk[0][0] < high:
                break
            found += chunk[bisect_left(chunk, (low,)) : bisect_left(chunk, (high,))]
            number += 1
        return found

    def __iter__(self) -> Iterator[Entry]:
        return (entry for chunk in self._chunks for entry in chunk)


_TIERS: tuple[type[_Scanned] | type[_Sorted] | type[_Chunked], ...] = (_Scanned, _Sorted, _Chunked)


class TieredIndex:
    """Entries (key, identity) in named partitions, found by a range of keys.

    A partition of more than ``small`` entries gets a sorted list, one of more than ``large`` gets
    chunks. On the way down it changes back only at half of these sizes, so a partition that goes
    up and down around a border does not change its structure each time. A move builds the new
    structure completely and then puts it in the place of the old one. Every method may be called
    from any thread; a move holds the lock for the time it takes.
    """

    def __init__(self, *, small: int = 32, large: int = 8192) -> None:
        if not 1 <= small < large:
            raise ValueError("1 <= small < large is needed")
        self._borders = (small, large)
        self._lock = threading.RLock()
        self._partitions: dict[Hashable, tuple[int, int, _Tier]] = {}  # tier, size, structure
        #: How often a partition was moved to another structure.
        self.moves = 0

    def add(self, partition: Hashable, key: Any, identity: Any) -> bool:
        """Add an entry; ``False`` if it is there already."""
        with self._lock:
            tier, size, held = self._partitions.get(partition) or (0, 0, _Scanned(()))
            if not held.add((key, identity)):
                return False
            self._settle(partition, tier, size + 1, held)
            return True

    def remove(self, partition: Hashable, key: Any, identity: Any) -> bool:
        """Take an entry out; ``False`` if it was not there."""
        with self._lock:
            if partition not in self._partitions:
                return False
            tier, size, held = self._partitions[partition]
            if not held.remove((key, identity)):
                return False
            if size == 1:
                del self._partitions[partition]
            else:
                self._settle(partition, tier, size - 1, held)
            return True

    def between(self, partition: Hashable, low: Any, high: Any) -> list[Entry]:
        """The entries with ``low <= key < high``, ordered by key and then by identity."""
        with self._lock:
            entry = self._partitions.get(partition)
            return [] if entry is None or not low < high else entry[2].between(low, high)

    def tier(self, partition: Hashable) -> str | None:
        """``scan``, ``sorted``, ``chunks``, or ``None`` for a partition without entries."""
        with self._lock:
            entry = self._partitions.get(partition)
            return None if entry is None else entry[2].name

    def _settle(self, partition: Hashable, tier: int, size: int, held: _Tier) -> None:
        wanted = tier
        if tier < 2 and size > self._borders[tier]:
            wanted = tier + 1
        elif tier > 0 and size < self._borders[tier - 1] / 2:
            wanted = tier - 1
        if wanted != tier:
            held = _TIERS[wanted](iter(held))
            self.moves += 1
        self._partitions[partition] = (wanted, size, held)
