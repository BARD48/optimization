"""The newest items with a term: through the index or by walking back, whichever reads less.

An index entry names all items that have a term, in no useful order; to find the newest twenty, all
of them must be looked at. Walking back from the newest item needs no index and stops after twenty
finds. The first way is quick for rare terms, the second for common ones, and the number of holders
says beforehand which is which.
"""

from __future__ import annotations

from collections.abc import Hashable, Iterable
from dataclasses import dataclass
from heapq import nlargest
from typing import Generic, Literal, TypeVar

Identity = TypeVar("Identity", bound=Hashable)
LookupPath = Literal["probe", "scan"]

#: What it costs to look at one item through the index, compared with one step of the walk.
PROBE_COST = 2.0


@dataclass(frozen=True)
class NewestFound(Generic[Identity]):
    """``items`` are newest first. ``path`` is the way they were found."""

    items: list[Identity]
    path: LookupPath
    share: float  #: the part of all items that has the term


class AdaptiveLookup(Generic[Identity]):
    """Items with sets of terms, in the order in which they were last put or touched.

    Not safe for concurrent use without a lock.
    """

    def __init__(self, items: Iterable[tuple[Identity, Iterable[str]]] = ()) -> None:
        # A dictionary keeps the order of insertion: taking an item out and putting it in again
        # makes it the newest, and no index entry has to change for that.
        self._terms: dict[Identity, frozenset[str]] = {}
        self._holders: dict[str, set[Identity]] = {}
        self._stamps: dict[Identity, int] = {}
        self._clock = 0
        for identity, terms in items:
            self.put(identity, terms)

    def __len__(self) -> int:
        return len(self._terms)

    def put(self, identity: Identity, terms: Iterable[str]) -> None:
        """Add an item, or replace its terms, and make it the newest."""
        new = frozenset(terms)
        old = self._terms.pop(identity, frozenset())
        self._forget(identity, old - new)
        for term in new - old:
            self._holders.setdefault(term, set()).add(identity)
        self._append(identity, new)

    def touch(self, identity: Identity) -> None:
        """Make an item the newest. Raises ``KeyError`` if it is not there."""
        self._append(identity, self._terms.pop(identity))

    def remove(self, identity: Identity) -> None:
        """Take an item out. Raises ``KeyError`` if it is not there."""
        self._forget(identity, self._terms.pop(identity))
        del self._stamps[identity]

    def newest(
        self, term: str, limit: int, *, path: LookupPath | None = None
    ) -> NewestFound[Identity]:
        """The ``limit`` newest items that have ``term``.

        The cheaper path is chosen unless ``path`` names one; the items are the same either way.
        """
        if limit < 0:
            raise ValueError("limit must not be negative")
        holders = self._holders.get(term, set())
        share = len(holders) / len(self._terms) if self._terms else 0.0
        if path is None:
            # If the holders are spread evenly, one step in 1 / share of the walk finds one.
            steps = limit / share if share else len(self._terms)
            path = "scan" if steps < len(holders) * PROBE_COST else "probe"
        if path == "probe":
            return NewestFound(nlargest(limit, holders, key=self._stamps.__getitem__), path, share)
        if path != "scan":
            raise ValueError(f"path must be 'probe' or 'scan', not {path!r}")
        found: list[Identity] = []
        wanted = min(limit, len(holders))  # known beforehand: no walk beyond the last holder
        if wanted:
            for identity, terms in reversed(self._terms.items()):
                if term in terms:
                    found.append(identity)
                    if len(found) == wanted:
                        break
        return NewestFound(found, path, share)

    def _append(self, identity: Identity, terms: frozenset[str]) -> None:
        self._terms[identity] = terms
        self._clock += 1
        self._stamps[identity] = self._clock

    def _forget(self, identity: Identity, terms: Iterable[str]) -> None:
        for term in terms:
            holders = self._holders[term]
            holders.discard(identity)
            if not holders:
                del self._holders[term]
