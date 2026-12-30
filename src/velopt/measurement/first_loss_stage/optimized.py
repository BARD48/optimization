"""Find the stage of a selection at which the right answer is lost.

A search finds candidates, filters them, reranks them and keeps a few. When the right item is not
among the few, the end score does not say which stage to improve. With the output of every stage
recorded, each known right item can be followed until the first stage where it is gone, and it can
be told apart whether it never came in, was thrown out, or was still there but ranked below the
limit.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Hashable, Iterable, Sequence
from dataclasses import dataclass

NEVER_ENTERED = "never entered"
DROPPED = "dropped"
CUT = "cut at the limit"


@dataclass(frozen=True)
class SelectionStage:
    """What one stage put out in one run, best first, and how many of it go on (``limit``)."""

    name: str
    run: Hashable
    items: Sequence[Hashable]
    limit: int | None = None

    def __post_init__(self) -> None:
        if self.limit is not None and self.limit < 0:
            raise ValueError("a limit must not be negative")


@dataclass(frozen=True)
class SelectionCase:
    """One query: its right items and the recorded stages, first stage first.

    Each right item is the set of its acceptable representatives, such as all passages that hold
    the answer: one of them is enough. ``group`` sorts cases into classes to be counted apart.
    """

    right: Sequence[Iterable[Hashable]]
    stages: Sequence[SelectionStage]
    group: str = "all"


@dataclass(frozen=True)
class Loss:
    """``stage`` is the first one that did not pass the item on; ``rank`` is set for a cut.

    ``recovered`` says that the last stage passed it on after all, through a later addition.
    """

    case: int
    item: int
    group: str
    stage: str
    how: str
    rank: int | None = None
    recovered: bool = False


@dataclass(frozen=True)
class LossReport:
    """``counts[group][(stage, how)]`` right items; ``survived[group]`` passed every stage."""

    stages: tuple[str, ...]
    total: dict[str, int]
    survived: dict[str, int]
    counts: dict[str, Counter[tuple[str, str]]]
    losses: tuple[Loss, ...]

    def by_stage(self) -> dict[str, int]:
        """Right items first lost at each stage, over all groups, in the order of the stages."""
        found = Counter(loss.stage for loss in self.losses)
        return {stage: found[stage] for stage in self.stages}


def first_loss(cases: Sequence[SelectionCase]) -> LossReport:
    """Follow every right item of every case through the stages.

    All cases must have the same stages in the same order, and the stages of one case the same
    ``run``; otherwise outputs of different runs would be compared. Raises ``ValueError`` for
    that, for a case without right items or a right item without representatives.
    """
    names: tuple[str, ...] = ()
    total: Counter[str] = Counter()
    survived: Counter[str] = Counter()
    counts: dict[str, Counter[tuple[str, str]]] = {}
    losses: list[Loss] = []
    for number, case in enumerate(cases):
        order = tuple(stage.name for stage in case.stages)
        names = names or order
        if not order or order != names or len(set(order)) != len(order):
            raise ValueError(f"case {number}: stages {order} instead of {names or 'at least one'}")
        if len({stage.run for stage in case.stages}) != 1:
            raise ValueError(f"case {number}: its stages are from different runs")
        if not case.right:
            raise ValueError(f"case {number} has no right item")
        positions = []
        for stage in case.stages:
            first: dict[Hashable, int] = {}
            for rank, item in enumerate(stage.items, 1):
                first.setdefault(item, rank)
            positions.append(first)
        found = counts.setdefault(case.group, Counter())
        for index, alternatives in enumerate(case.right):
            wanted = frozenset(alternatives)
            if not wanted:
                raise ValueError(f"case {number}: right item {index} has no representative")
            total[case.group] += 1
            ranks = [
                min((first[item] for item in wanted if item in first), default=None)
                for first in positions
            ]
            passed = [
                rank is not None and (stage.limit is None or rank <= stage.limit)
                for rank, stage in zip(ranks, case.stages, strict=True)
            ]
            if all(passed):
                survived[case.group] += 1
                continue
            at = passed.index(False)
            lost_rank = ranks[at]
            how = CUT if lost_rank is not None else NEVER_ENTERED if at == 0 else DROPPED
            found[names[at], how] += 1
            losses.append(
                Loss(number, index, case.group, names[at], how, lost_rank, recovered=passed[-1])
            )
    return LossReport(names, dict(total), dict(survived), counts, tuple(losses))
