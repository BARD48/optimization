"""Access decisions for users and documents while an administrator edits the rules one by one."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.caching.selective_invalidation import Rule, RuleCache, deny_overrides
from velopt.caching.selective_invalidation.baseline import HashedRules

Request = tuple[str, str, str]  # user, action, path
EDITS = 10


@dataclass(frozen=True)
class Work:
    versions: list[list[Rule]]
    requests: list[Request]


@dataclass(frozen=True)
class Outcome:
    decisions: list[list[bool]]
    evaluated: int


def matches(condition: tuple[str, str, str], request: Request) -> bool:
    """User and action must be equal or ``*``, and the path must begin with the rule's."""
    user, action, path = condition
    return request[2].startswith(path) and user in ("*", request[0]) and action in ("*", request[1])


def work(rules: int, users: int, seed: int = 1) -> Work:
    pick = random.Random(seed)
    folders = [f"/team-{number}/" for number in range(30)]

    def rule(number: int) -> Rule:
        condition = (
            pick.choice(["*", f"user-{pick.randrange(users)}"]),
            pick.choice(["*", "read", "write"]),
            pick.choice(folders),
        )
        return Rule(number, "deny" if pick.random() < 0.3 else "allow", condition)

    versions = [[rule(number) for number in range(rules)]]
    for edit in range(EDITS):
        changed = list(versions[-1])
        changed[pick.randrange(rules)] = rule(rules + edit)
        versions.append(changed)
    requests = [
        (f"user-{user}", action, f"{pick.choice(folders)}file-{pick.randrange(5)}")
        for user in range(users)
        for action in ("read", "write")
    ]
    return Work(versions, requests)


def _with(kind: Any) -> Callable[[Work], Outcome]:
    def run(job: Work) -> Outcome:
        evaluated = 0

        def evaluate(rules: Any, match: Any, request: Any) -> bool:
            nonlocal evaluated
            evaluated += 1
            return deny_overrides(rules, match, request)

        cache = kind(job.versions[0], matches, evaluate=evaluate)
        decisions = []
        for rules in job.versions:
            cache.replace(rules)
            decisions.append([cache.decide(request) for request in job.requests])
        return Outcome(decisions, evaluated)

    return run


SUITE = Suite(
    technique="caching.selective_invalidation",
    variants=(
        Variant("hash of all rules", _with(HashedRules)),
        Variant("only what can turn", _with(RuleCache)),
    ),
    datasets={
        "small": lambda: work(50, 50),
        "medium": lambda: work(100, 200),
        "large": lambda: work(200, 500),
    },
    equivalent=lambda expected, result: expected.decisions == result.decisions,
    observe=lambda r: {"evaluated": r.evaluated},
    notes=f"{EDITS} edits; after each one every request is decided again",
)
