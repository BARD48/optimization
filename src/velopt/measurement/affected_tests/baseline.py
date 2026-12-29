"""The usual way: every change runs every test."""

from __future__ import annotations

from collections.abc import Iterable
from fnmatch import fnmatchcase


def all_tests(paths: Iterable[str]) -> list[str]:
    """Every file that pytest would take for a test file by its name."""
    return sorted(
        path
        for path in paths
        if any(fnmatchcase(path.rsplit("/", 1)[-1], name) for name in ("test_*.py", "*_test.py"))
    )
