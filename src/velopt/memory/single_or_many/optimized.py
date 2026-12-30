"""A multi-map for data in which most keys have a single value.

``dict[str, list]`` makes a list for every key, also for the many keys with one value. Here a lone
value sits in the dictionary itself, and a list appears with the second one. Callers never see the
difference: every read gives a tuple.
"""

from __future__ import annotations

from collections.abc import Hashable, Iterable, Iterator
from typing import Any, Generic, TypeVar

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")

_ABSENT: Any = object()


class _Several(list[Any]):
    """The values of a key that has more than one.

    A private type, so a value that is a list or a tuple itself can never be mistaken for it.
    """

    __slots__ = ()


class OneOrMany(Generic[K, V]):
    """Values by key, in the order they were added, duplicates included.

    Any value is allowed, also ``None``, tuples and lists. Reading from several threads is safe;
    adding while others read or add needs a lock of the caller's.
    """

    __slots__ = ("_values",)

    def __init__(self, pairs: Iterable[tuple[K, V]] = ()) -> None:
        self._values: dict[K, Any] = {}
        for key, value in pairs:
            self.add(key, value)

    def add(self, key: K, value: V) -> None:
        """Append ``value`` to the values of ``key``."""
        held = self._values.get(key, _ABSENT)
        if held is _ABSENT:
            self._values[key] = value
        elif type(held) is _Several:
            held.append(value)
        else:
            self._values[key] = _Several((held, value))

    def __getitem__(self, key: K) -> tuple[V, ...]:
        """All values of ``key``; ``KeyError`` if it has none."""
        held = self._values[key]
        return tuple(held) if type(held) is _Several else (held,)

    def get(self, key: K) -> tuple[V, ...]:
        """All values of ``key``; an empty tuple if it has none."""
        return self[key] if key in self._values else ()

    def items(self) -> Iterator[tuple[K, tuple[V, ...]]]:
        return ((key, self[key]) for key in self._values)

    def __contains__(self, key: object) -> bool:
        return key in self._values

    def __iter__(self) -> Iterator[K]:
        return iter(self._values)

    def __len__(self) -> int:
        """The number of keys."""
        return len(self._values)
