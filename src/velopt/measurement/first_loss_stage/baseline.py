"""The usual way: look at the end only."""

from __future__ import annotations

from collections.abc import Sequence

from velopt.measurement.first_loss_stage.optimized import SelectionCase


def end_recall(cases: Sequence[SelectionCase]) -> tuple[int, int]:
    """How many right items the last stage passed on, and how many there were."""
    found = total = 0
    for case in cases:
        last = case.stages[-1]
        kept = set(last.items[: last.limit])
        total += len(case.right)
        found += sum(not kept.isdisjoint(alternatives) for alternatives in case.right)
    return found, total
