"""The usual way: a number in a script, and the build fails when there are more."""

from __future__ import annotations

from collections.abc import Mapping, Sequence


def within_limits(found: Mapping[str, Sequence[object]], limits: Mapping[str, int]) -> bool:
    """``found`` holds the instances of each pattern. A pattern that is not there counts as none."""
    return all(len(found.get(name, ())) <= limit for name, limit in limits.items())
