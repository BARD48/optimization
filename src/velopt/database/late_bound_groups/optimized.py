"""Records name groups; who is in them is found out when somebody asks.

A record that carries the expanded list of its readers must be rewritten, and indexed again,
whenever one person joins or leaves a group. A record that carries the names of the groups never
changes for that. Instead the caller's groups, with all the groups those belong to, are collected
once per request and compared with the record's names: visible if one of them is allowed and none
is denied.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Collection, Mapping

#: The groups a person or account belongs to directly; ``None`` for an unknown identity.
DirectGroups = Callable[[str], Collection[str] | None]
#: For each of these groups the groups that contain it. Groups without any may be left out.
ParentGroups = Callable[[frozenset[str]], Mapping[str, Collection[str]]]


class TooManyGroups(Exception):
    """A caller belongs to more groups than allowed. The list is not cut, the request refused."""


def may_see(
    principals: Collection[str], allow: Collection[str], deny: Collection[str] = ()
) -> bool:
    """Whether a caller with these ``principals`` may see a record. A deny wins over any allow.

    No principals see nothing, and a record that allows nobody is seen by nobody. In a database the
    same test is, for PostgreSQL arrays, ``allow && %s AND NOT deny && %s``.
    """
    held = principals if isinstance(principals, set | frozenset) else set(principals)
    return not held.isdisjoint(allow) and held.isdisjoint(deny)


class GroupResolver:
    """The principals of an identity: its own name and every group it is in, however deeply.

    ``direct`` and ``parents`` read the memberships; ``parents`` is asked once for each level of
    nesting, with all groups of that level. Groups that contain each other are no problem. Names of
    groups and identities share one name space, so prefix them if they could collide.

    With ``ttl`` above 0 a result is reused for that many seconds, counted from when it was read,
    so a change of membership is seen at most ``ttl`` seconds late. At most ``max_cached``
    identities are kept, the least recently used leave first. Safe to share between threads; two
    of them may load the same identity at once.

    Raises :class:`TooManyGroups` above ``max_groups``. Errors of the loaders pass through and
    nothing is cached then.
    """

    def __init__(
        self,
        direct: DirectGroups,
        parents: ParentGroups,
        *,
        ttl: float = 0.0,
        max_groups: int = 1000,
        max_cached: int = 10_000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if ttl < 0 or max_groups < 0 or max_cached < 1:
            raise ValueError("ttl and max_groups must not be negative, max_cached at least 1")
        self._direct, self._parents = direct, parents
        self._ttl, self._max_groups, self._max_cached = ttl, max_groups, max_cached
        self._clock = clock
        self._cache: OrderedDict[str, tuple[float, frozenset[str]]] = OrderedDict()
        self._lock = threading.Lock()
        self._generation = 0

    def principals(self, identity: str) -> frozenset[str]:
        """``identity`` and its groups; empty, so that nothing is visible, if it is unknown."""
        started = self._clock()
        with self._lock:
            generation = self._generation
            entry = self._cache.get(identity)
            if entry is not None:
                if started < entry[0]:
                    self._cache.move_to_end(identity)
                    return entry[1]
                del self._cache[identity]
        found = self._load(identity)
        if self._ttl > 0:
            with self._lock:
                # A result read before an invalidate() must not come back after it.
                if generation == self._generation:
                    self._cache[identity] = (started + self._ttl, found)
                    self._cache.move_to_end(identity)
                    while len(self._cache) > self._max_cached:
                        self._cache.popitem(last=False)
        return found

    def invalidate(self, identity: str | None = None) -> None:
        """Forget one identity, or all after a change in the groups themselves."""
        with self._lock:
            self._generation += 1
            if identity is None:
                self._cache.clear()
            else:
                self._cache.pop(identity, None)

    def _load(self, identity: str) -> frozenset[str]:
        direct = self._direct(identity)
        if direct is None:
            return frozenset()
        groups: set[str] = set()
        level = frozenset(direct)
        while level:
            groups |= level
            if len(groups) > self._max_groups:
                raise TooManyGroups(f"{identity!r} is in more than {self._max_groups} groups")
            above = self._parents(level)
            level = frozenset(name for names in above.values() for name in names) - groups
        return frozenset(groups | {identity})
