"""Many made-up deployments: how many that can exceed a limit does each way find?"""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database.connection_budget import baseline, optimized
from velopt.database.connection_budget.optimized import Budget, Finding, Use

Deployment = tuple[list[Use], Budget]
Result = list[tuple[Deployment, list[Finding]]]


def deployments(count: int, seed: int = 1) -> list[Deployment]:
    pick = random.Random(seed)
    made = []
    for _ in range(count):
        uses = [
            Use(
                name=f"service-{number}",
                ceiling=pick.choice((2, 5, 10, 20, 120)),
                processes=pick.randint(1, 4),
                replicas=pick.randint(1, 3),
                single=pick.randint(0, 2),
                role=pick.choice(("app", "worker", None)),
            )
            for number in range(pick.randint(1, 6))
        ]
        made.append((uses, Budget(server=100, reserved=5, roles={"app": 60, "worker": 40})))
    return made


def _variant(check: Callable[[list[Use], Budget], list[Finding]]) -> Callable[[Any], Result]:
    return lambda made: [((uses, budget), check(uses, budget)) for uses, budget in made]


def _count_one_by_one(uses: list[Use], limit: str) -> int:
    """The connections below a limit, counted like a server would: each one when it is opened."""
    count = 0
    for use in uses:
        if limit in ("server", f"role {use.role}"):
            for _replica in range(use.replicas):
                for _process in range(use.processes):
                    count += len([*range(use.ceiling), *range(use.single)])
    return count


def finds_no_less(expected: Result, result: Result) -> bool:
    """All limits the reference found are found, and every sum is what counting gives."""
    if [made for made, _ in expected] != [made for made, _ in result]:
        return False
    for (_, usual), ((uses, _), findings) in zip(expected, result, strict=True):
        if not {f.limit for f in usual} <= {f.limit for f in findings}:
            return False
        for finding in findings:
            counted = _count_one_by_one(uses, finding.limit)
            if not finding.allowed < finding.needed == counted:
                return False
    return True


SUITE = Suite(
    technique="database.connection_budget",
    variants=(
        Variant("each pool", _variant(baseline.check_each_pool)),
        Variant("the whole budget", _variant(optimized.check_budget)),
    ),
    datasets={
        "small": lambda: deployments(100),
        "medium": lambda: deployments(2_000),
        "large": lambda: deployments(10_000),
    },
    equivalent=finds_no_less,
    observe=lambda result: {
        "deployments": len(result),
        "found_too_large": sum(bool(findings) for _, findings in result),
    },
    time_is_secondary=True,
    notes="both ways must agree where a single pool is too large; the sum finds the others",
)
