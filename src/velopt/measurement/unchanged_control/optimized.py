"""Compare two arms by a control that the change cannot have touched.

Between "before" and "after" more changes than the code: the machine gets warm, a provider answers
slower in the evening. If every window also measures something that the change cannot affect, that
control shows how much the surroundings moved. Dividing by it takes their share out, and a window
in which it moved too far is not used at all. Without a control there is no verdict.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from statistics import median


@dataclass(frozen=True)
class ControlledWindow:
    """One stretch of a run: the cost of interest, and the control's cost in the same stretch."""

    cost: float
    control: float | None


@dataclass(frozen=True)
class AdjustedRatio:
    """After divided by before. ``ratio`` is ``None`` when nothing may be said; see ``reason``.

    ``raw`` is what a comparison without a control would have said, and ``drift`` is how much the
    control itself moved: 1.2 means that the surroundings became 20 % slower.
    """

    ratio: float | None
    raw: float | None
    drift: float | None
    used: int
    void: int
    reason: str = ""


def _known(value: float | None) -> bool:
    return value is not None and math.isfinite(value) and value > 0


def adjusted_ratio(
    before: Sequence[ControlledWindow],
    after: Sequence[ControlledWindow],
    *,
    max_shift: float | None = None,
    min_windows: int = 3,
) -> AdjustedRatio:
    """The change of ``cost`` that the control does not explain.

    Every window's cost is divided by its own control, and the medians of both arms are compared.
    ``max_shift`` leaves out windows whose control lies further than that share from the median
    control of all windows; 0.1 allows 10 %. A window without a usable control is left out too.
    With fewer than ``min_windows`` left in an arm the ratio is ``None``.

    The cost must grow in proportion with the control when the surroundings change. Raises
    ``ValueError`` for a cost that is not a positive number or an impossible limit.
    """
    if min_windows < 1 or (max_shift is not None and not max_shift > 0):
        raise ValueError("min_windows must be at least 1 and max_shift above 0")
    if not all(_known(window.cost) for window in (*before, *after)):
        raise ValueError("costs must be positive numbers")
    arms = [[w for w in arm if _known(w.control)] for arm in (before, after)]
    missing = len(before) + len(after) - sum(map(len, arms))
    level = median([w.control or 0.0 for arm in arms for w in arm]) if any(arms) else 0.0
    if max_shift is not None:
        near = math.log1p(max_shift)
        arms = [[w for w in arm if abs(math.log((w.control or 0) / level)) <= near] for arm in arms]
    used = sum(map(len, arms))
    void = len(before) + len(after) - used
    raw = (
        median(w.cost for w in after) / median(w.cost for w in before) if before and after else None
    )
    if min(map(len, arms)) < min_windows:
        reason = (
            f"{len(arms[0])} and {len(arms[1])} usable windows, {min_windows} are needed: "
            f"{missing} without a control, {void - missing} in which it moved"
        )
        return AdjustedRatio(None, raw, None, used, void, reason)
    first, second = ([w.control or 0.0 for w in arm] for arm in arms)
    costs = [median(w.cost / (w.control or 1.0) for w in arm) for arm in arms]
    return AdjustedRatio(costs[1] / costs[0], raw, median(second) / median(first), used, void)
