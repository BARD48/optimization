"""Runs of a loop that needs some facts, and now and then gets stuck on a call it has made.

A stuck loop repeats its call, sometimes in other letter case. Some runs get going again when they
read a warning, others only when the option is gone.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.reliability.repeated_call_guard import baseline, optimized

STEP_LIMIT = 40
OPTIONS = ("search", "open", "list", "compare")


@dataclass(frozen=True)
class Run:
    needed: list[tuple[str, int]]
    #: After so many facts the loop is stuck; ``None`` for a loop that never is.
    stuck_at: int | None
    listens: bool


@dataclass
class Outcome:
    facts: list[dict[tuple[str, int], str]]
    calls: int = 0
    steps: int = 0
    unfinished: int = 0


def _runs(count: int) -> list[Run]:
    pick, runs = random.Random(count), []
    for _ in range(count):
        needed = [(pick.choice(OPTIONS), pick.randrange(10_000)) for _ in range(pick.randint(3, 9))]
        needed = list(dict.fromkeys(needed))
        stuck_at = pick.randint(1, len(needed)) if pick.random() < 0.3 else None
        runs.append(Run(needed, stuck_at, pick.random() < 0.7))
    return runs


Guard = baseline.RunEach | optimized.RepeatGuard


def _loop(run: Run, guard: Guard, outcome: Outcome) -> dict[tuple[str, int], str]:
    facts: dict[tuple[str, int], str] = {}
    waiting = list(run.needed)
    stuck = False
    last = waiting[0]
    for step in range(STEP_LIMIT):
        waiting = [fact for fact in waiting if fact[0] not in guard.withdrawn]
        if not waiting and not stuck:
            return facts
        outcome.steps += 1
        name, number = last if stuck else waiting[0]
        spelling = "Item" if stuck and step % 3 == 0 else "item"
        arguments = {"what": spelling, "number": number}
        advice = guard.before(name, arguments)
        warning = advice.warning
        if advice.run:
            outcome.calls += 1
            answer = f"{name} {number * 7919 % 10_007}"
            warning = guard.after(name, arguments, answer)
            facts[(name, number)] = answer
        if stuck:
            stuck = name not in guard.withdrawn and not (warning and run.listens)
        else:
            last = waiting.pop(0)
            stuck = len(facts) == run.stuck_at
    outcome.unfinished += 1
    return facts


def _all(make: Callable[[], Guard]) -> Callable[[list[Run]], Outcome]:
    def run(runs: list[Run]) -> Outcome:
        outcome = Outcome([])
        for each in runs:
            outcome.facts.append(_loop(each, make(), outcome))
        return outcome

    return run


def _same_facts(expected: Outcome, result: Outcome) -> bool:
    """Every fact that both have is the same, and the guard never has fewer runs finished."""
    pairs = list(zip(expected.facts, result.facts, strict=True))
    return result.unfinished <= expected.unfinished and all(
        one[key] == other[key] for one, other in pairs for key in one.keys() & other.keys()
    )


SUITE = Suite(
    technique="reliability.repeated_call_guard",
    variants=(
        Variant("run each call", _all(baseline.RunEach)),
        Variant("guard", _all(optimized.RepeatGuard)),
    ),
    datasets={
        "small": lambda: _runs(100),
        "medium": lambda: _runs(1000),
        "large": lambda: _runs(5000),
    },
    equivalent=_same_facts,
    observe=lambda outcome: {
        "calls_made": outcome.calls,
        "steps": outcome.steps,
        "runs_at_the_step_limit": outcome.unfinished,
        "facts_found": sum(map(len, outcome.facts)),
    },
    time_is_secondary=True,
    notes="calls take no time here, so the time is the price of the guard; 30% of runs get stuck",
)
