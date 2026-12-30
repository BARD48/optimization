"""The usual way: the two lists must be equal, row by row."""

from __future__ import annotations

from collections.abc import Sequence

from velopt.measurement.tie_aware_equality.optimized import Row


def equal_lists(
    expected: Sequence[Row], actual: Sequence[Row], *, limit: int | None = None
) -> bool:
    """Whether ``actual`` is exactly the first ``limit`` rows of ``expected``."""
    return list(expected[:limit]) == list(actual)
