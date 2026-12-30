"""Should this cache be built? Made-up caches and users, whose right answer is known."""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.repeat_share_sweep.baseline import one_workload
from velopt.measurement.repeat_share_sweep.optimized import sweep

TESTED = 0.5  #: the share in the one workload


@dataclass(frozen=True)
class Proposal:
    """Costs in made-up units, and the share of repeats of the people who will use it."""

    lookup: float
    real_share: float
    compute: float = 1.0

    def without(self, trace: Sequence[int]) -> float:
        return self.compute * len(trace)

    def with_cache(self, trace: Sequence[int]) -> float:
        cache: dict[int, bool] = {}
        cost = 0.0
        for key in trace:
            cost += self.lookup
            if key not in cache:
                cache[key] = True
                cost += self.compute
        return cost

    @property
    def pays(self) -> bool:
        return self.lookup < self.real_share * self.compute


@dataclass(frozen=True)
class Advice:
    as_tested: tuple[bool, ...]  #: for users who repeat as often as the one workload
    wrong: int
    others: int


def make_proposals(count: int, seed: int = 1) -> list[Proposal]:
    """Half of them have users like the one workload; nobody is close to the break-even point."""
    pick = random.Random(seed)
    found: list[Proposal] = []
    while len(found) < count:
        share = TESTED if len(found) % 2 == 0 else pick.uniform(0.02, 0.9)
        proposal = Proposal(pick.uniform(0.02, 0.8), share)
        if abs(proposal.lookup - share) > 0.08:
            found.append(proposal)
    return found


def _all(advise: Callable[[Proposal], bool]) -> Callable[[list[Proposal]], Advice]:
    def run(proposals: list[Proposal]) -> Advice:
        said = [(proposal, advise(proposal)) for proposal in proposals]
        others = [(p, advice) for p, advice in said if p.real_share != TESTED]
        return Advice(
            tuple(advice for p, advice in said if p.real_share == TESTED),
            sum(advice != p.pays for p, advice in others),
            len(others),
        )

    return run


def _one(proposal: Proposal) -> bool:
    return one_workload(proposal.without, proposal.with_cache, share=TESTED) < 1


def _swept(proposal: Proposal) -> bool:
    crossing = sweep(proposal.without, proposal.with_cache, count=100, rounds=1).crossing
    return crossing is not None and crossing < proposal.real_share


def _facts(advice: Advice) -> Mapping[str, float]:
    return {"wrong_advice": advice.wrong, "users_unlike_the_workload": advice.others}


SUITE = Suite(
    technique="measurement.repeat_share_sweep",
    variants=(Variant("one workload", _all(_one)), Variant("sweep", _all(_swept))),
    datasets={
        "small": lambda: make_proposals(10),
        "medium": lambda: make_proposals(40),
        "large": lambda: make_proposals(120),
    },
    equivalent=lambda a, b: a.as_tested == b.as_tested,
    observe=_facts,
    time_is_secondary=True,
    notes="where users repeat like the one workload, both must give the same advice",
)
