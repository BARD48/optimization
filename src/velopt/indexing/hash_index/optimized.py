"""Records found by key through a dictionary of positions instead of a walk over all of them."""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Callable, Hashable, Iterable, Iterator
from typing import Generic, TypeVar

T = TypeVar("T")


class UnhashableKey(TypeError):
    """A key cannot be looked up in a dictionary, for example because it is a list."""


def _checked(key: Hashable, what: str) -> Hashable:
    try:
        hash(key)
    except TypeError as error:
        raise UnhashableKey(f"{what} {key!r}: {error}") from None
    return key


class RecordIndex(Generic[T]):
    """Records in the order they were added, with an index over ``key(record)``.

    Every record has a position: the first is 0, and a position is never used again. A record's
    key is read once, when it is added; if a change to the record alters its key, remove the
    record and add it again. Reads may run in several threads while no thread adds or removes.
    """

    def __init__(self, records: Iterable[T], key: Callable[[T], Hashable]) -> None:
        self._key = key
        self._next = 0
        self._records: dict[int, tuple[Hashable, T]] = {}
        self._positions: dict[Hashable, list[int]] = {}
        for record in records:
            self.add(record)

    def __len__(self) -> int:
        return len(self._records)

    def __iter__(self) -> Iterator[T]:
        return (record for _, record in self._records.values())

    def add(self, record: T) -> int:
        """Append ``record`` and return its position. Raises :class:`UnhashableKey`."""
        key = _checked(self._key(record), "the record's key")
        position = self._next
        self._next += 1
        self._records[position] = (key, record)
        self._positions.setdefault(key, []).append(position)
        return position

    def remove(self, position: int) -> T:
        """Take out the record at ``position`` and return it. Raises ``KeyError`` if none is there.

        Records may be equal to each other, so the position says which one is meant.
        """
        key, record = self._records.pop(position)
        positions = self._positions[key]
        del positions[bisect_left(positions, position)]
        if not positions:
            del self._positions[key]
        return record

    def positions(self, key: Hashable) -> list[int]:
        """The positions of the records with ``key``, lowest first."""
        return list(self._positions.get(_checked(key, "the key"), ()))

    def find(self, key: Hashable) -> list[T]:
        """The records with ``key`` in their original order; empty if there are none."""
        records = self._records
        return [records[p][1] for p in self._positions.get(_checked(key, "the key"), ())]

    def find_any(self, keys: Iterable[Hashable]) -> list[T]:
        """The records with any of ``keys``, in their original order, each once."""
        wanted = dict.fromkeys(_checked(key, "the key") for key in keys)
        found = sorted(p for key in wanted for p in self._positions.get(key, ()))
        return [self._records[p][1] for p in found]
