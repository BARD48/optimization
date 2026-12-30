"""When is a missing component noticed: by a check at start, or by requests that fail?"""

from __future__ import annotations

import random
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.reliability.fail_first_guard.baseline import serve_and_see
from velopt.reliability.fail_first_guard.optimized import Check, CheckFailed, check_startup


@dataclass(frozen=True)
class Deployment:
    checks: list[Check]
    requests: list[tuple[str, ...]]


@dataclass(frozen=True)
class Found:
    problems: frozenset[str]
    failed_requests: int


def _component(name: str, missing: bool) -> Check:
    def run() -> int:
        if missing:
            raise CheckFailed("not reachable")
        return sum(range(200))  # a little work, as a ping would be

    return Check(name, run)


def deployment(components: int, missing: int, requests: int) -> Deployment:
    pick = random.Random(components)
    names = [f"component {number}" for number in range(components)]
    gone = set(pick.sample(names, missing))
    # Every component is somebody's first need, so that the late way finds all of them too.
    traffic = [(name,) for name in names] + [tuple(pick.sample(names, 2)) for _ in range(requests)]
    pick.shuffle(traffic)
    return Deployment([_component(name, name in gone) for name in names], traffic)


def _late(given: Deployment) -> Found:
    report = serve_and_see(given.checks, given.requests)
    return Found(frozenset(report.problems), report.failed_requests)


def _first(given: Deployment) -> Found:
    report = check_startup(given.checks)
    # Not ready means: this instance takes no request, so none can fail.
    return Found(frozenset(finding.name for finding in report.problems), 0)


SUITE = Suite(
    technique="reliability.fail_first_guard",
    variants=(Variant("requests find out", _late), Variant("checks at start", _first)),
    datasets={
        "small": lambda: deployment(8, 2, 500),
        "medium": lambda: deployment(20, 3, 5_000),
        "large": lambda: deployment(40, 4, 50_000),
    },
    equivalent=lambda a, b: a.problems == b.problems,
    observe=lambda found: {
        "problems": len(found.problems),
        "failed_requests": found.failed_requests,
    },
    time_is_secondary=True,
    notes="both must find the same missing components",
)
