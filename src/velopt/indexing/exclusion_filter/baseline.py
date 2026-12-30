"""The usual way: name everybody who is allowed, however many they are."""

from __future__ import annotations

from collections.abc import Hashable, Iterable

from velopt.indexing.exclusion_filter.optimized import MemberFilter


def include_filter(allowed: Iterable[Hashable], universe: Iterable[Hashable]) -> MemberFilter:
    """A filter that lists all allowed members. ``universe`` is not needed for it."""
    members = frozenset(allowed)
    return MemberFilter("include", members - {None}, None in members)
