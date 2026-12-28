"""The usual way: what the source does not show is deleted."""

from __future__ import annotations

from collections.abc import Iterable


def deletions(existing: Iterable[str], present: Iterable[str]) -> frozenset[str]:
    return frozenset(existing).difference(present)
