"""The usual way: every change runs every job."""

from __future__ import annotations

from collections.abc import Iterable

from velopt.indexing.affected_only.optimized import DependencyMap, Selection


def all_jobs(changed: Iterable[str] | None, dependencies: DependencyMap) -> Selection:
    """Always right, and always the full price."""
    return Selection(tuple(dependencies.jobs), True, "every change runs everything")
