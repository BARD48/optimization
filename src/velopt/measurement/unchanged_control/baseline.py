"""The usual way: the cost after the change divided by the cost before it."""

from __future__ import annotations

from collections.abc import Sequence
from statistics import median

from velopt.measurement.unchanged_control.optimized import ControlledWindow


def raw_ratio(before: Sequence[ControlledWindow], after: Sequence[ControlledWindow]) -> float:
    """The medians divided. Whatever else changed between the arms counts as an effect."""
    return median(w.cost for w in after) / median(w.cost for w in before)
