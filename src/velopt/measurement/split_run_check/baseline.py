"""The usual way: one pattern for each part, and green if every part is green."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from fnmatch import fnmatchcase


def split_by_patterns(items: Sequence[str], patterns: Mapping[str, str]) -> dict[str, list[str]]:
    """What each pattern matches. What matches none of them is in no part."""
    return {
        name: [item for item in items if fnmatchcase(item, pattern)]
        for name, pattern in patterns.items()
    }


def all_green(exit_codes: Sequence[int]) -> bool:
    return all(code == 0 for code in exit_codes)
