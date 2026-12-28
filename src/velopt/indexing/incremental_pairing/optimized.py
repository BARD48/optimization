"""Keep the set of matching pairs up to date while items come, change and go.

Two items can match only if they have something in common. A function names these things (the
keys), an index leads from a key to the items that have it, and a new item is compared only with
the items it shares a key with.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable
from dataclasses import dataclass, field
from typing import Generic, TypeVar

T = TypeVar("T")
Identity = Hashable
Pair = tuple[Identity, Identity]


@dataclass(frozen=True)
class PairChange:
    """What a step did to the pairs. In a pair, the item that was known first stands first."""

    added: set[Pair] = field(default_factory=set)
    retracted: set[Pair] = field(default_factory=set)


@dataclass
class _Member(Generic[T]):
    number: int
    item: T
    keys: frozenset[Hashable]
    partners: set[Identity]


class PairKeeper(Generic[T]):
    """The matching pairs among a changing set of items.

    ``matches(a, b)`` decides whether two items match; it must be symmetric. ``keys(item)`` returns
    the item's keys. The kept pairs are complete if any two matching items share at least one key.
    Where that cannot be promised, :meth:`full_pass` finds what the keys miss.

    If ``keys`` or ``matches`` raises, nothing changes. Not safe for concurrent use without a lock.
    """

    def __init__(
        self, keys: Callable[[T], Iterable[Hashable]], matches: Callable[[T, T], object]
    ) -> None:
        self._keys = keys
        self._matches = matches
        self._members: dict[Identity, _Member[T]] = {}
        self._having: dict[Hashable, set[Identity]] = {}
        self._next = 0
        self.compared = 0  #: how often ``matches`` was called

    def __len__(self) -> int:
        return len(self._members)

    def pairs(self) -> set[Pair]:
        """All pairs that are known now."""
        return {
            self._pair(identity, partner)
            for identity, member in self._members.items()
            for partner in member.partners
        }

    def put(self, identity: Identity, item: T) -> PairChange:
        """Add an item, or replace the one with the same identity, and return the changed pairs."""
        keys = frozenset(self._keys(item))
        nearby = {other for key in keys for other in self._having.get(key, ())}
        nearby.discard(identity)
        partners = {other for other in nearby if self._compare(item, self._members[other].item)}

        old = self._members.get(identity)
        before = old.partners if old else set()
        if old:
            number = old.number
            self._forget_keys(identity, old.keys - keys)
        else:
            number = self._next
            self._next += 1
        self._members[identity] = _Member(number, item, keys, partners)
        for key in keys:
            self._having.setdefault(key, set()).add(identity)
        for other in before - partners:
            self._members[other].partners.discard(identity)
        for other in partners - before:
            self._members[other].partners.add(identity)
        return PairChange(
            {self._pair(identity, other) for other in partners - before},
            {self._pair(identity, other) for other in before - partners},
        )

    def remove(self, identity: Identity) -> PairChange:
        """Take an item out; its pairs are retracted. Raises ``KeyError`` if it is not there."""
        member = self._members[identity]
        retracted = {self._pair(identity, other) for other in member.partners}
        for other in member.partners:
            self._members[other].partners.discard(identity)
        self._forget_keys(identity, member.keys)
        del self._members[identity]
        return PairChange(set(), retracted)

    def full_pass(self) -> set[Pair]:
        """Compare all items that share no key, keep the pairs found, and return them.

        This is the full quadratic work. An empty answer says that the keys missed nothing in the
        present items. A pair found here stays until one of its items is replaced or removed.
        """
        members = list(self._members.items())
        missed = [
            (first, second)
            for at, (first, one) in enumerate(members)
            for second, two in members[at + 1 :]
            if one.keys.isdisjoint(two.keys)
            and second not in one.partners
            and self._compare(one.item, two.item)
        ]
        for first, second in missed:
            self._members[first].partners.add(second)
            self._members[second].partners.add(first)
        return {self._pair(first, second) for first, second in missed}

    def _compare(self, a: T, b: T) -> bool:
        self.compared += 1
        return bool(self._matches(a, b))

    def _pair(self, a: Identity, b: Identity) -> Pair:
        return (a, b) if self._members[a].number < self._members[b].number else (b, a)

    def _forget_keys(self, identity: Identity, keys: Iterable[Hashable]) -> None:
        for key in keys:
            holders = self._having[key]
            holders.discard(identity)
            if not holders:
                del self._having[key]
