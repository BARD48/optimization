"""One day of users, a bulk job and tests, all on the same daily budget."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta

from velopt.bench import Suite, Variant
from velopt.reliability.budget_shares import baseline, optimized

MIDNIGHT = datetime(2030, 5, 6, tzinfo=UTC)


@dataclass(frozen=True)
class Day:
    total: int
    #: (minute of the day, kind, number of the request)
    requests: list[tuple[int, str, int]]


@dataclass(frozen=True)
class Outcome:
    total: int
    answers: dict[int, int]
    failed: dict[str, int]
    given_up_before_the_last_step: int
    used: int


def _day(users: int) -> Day:
    """The budget is enough for all users and a part of the rest."""
    pick, requests = random.Random(users), []
    for _ in range(users):
        requests.append((int(pick.triangular(7 * 60, 23 * 60, 14 * 60)), "users"))
    for _ in range(3 * users):
        requests.append((pick.randint(0, 24 * 60 - 1), "bulk"))
    for _ in range(users // 2):
        requests.append((pick.randint(9 * 60, 11 * 60), "tests"))
    requests.sort()
    return Day(6 * users, [(minute, kind, n) for n, (minute, kind) in enumerate(requests)])


Spend = Callable[[str, bool], bool]


def _through(
    make: Callable[[int, Callable[[], datetime]], tuple[Spend, Callable[[], None]]],
) -> Callable[[Day], Outcome]:
    def run(day: Day) -> Outcome:
        now = MIDNIGHT
        spend, close = make(day.total, lambda: now)
        answers, failed, given_up, used = {}, {"users": 0, "bulk": 0, "tests": 0}, 0, 0
        try:
            for minute, kind, number in day.requests:
                now = MIDNIGHT + timedelta(minutes=minute)
                for step in range(3):  # two steps to gather, and the last one that answers
                    if not spend(kind, step == 2 and kind == "users"):
                        failed[kind] += 1
                        given_up += step == 2
                        break
                    used += 1
                else:
                    answers[number] = number * number
        finally:
            close()
        return Outcome(day.total, answers, failed, given_up, used)

    return run


def _one_pool(total: int, clock: Callable[[], datetime]) -> tuple[Spend, Callable[[], None]]:
    pool = baseline.OnePool(":memory:", total=total, clock=clock)
    return lambda kind, final: pool.spend(kind, final=final), pool.close


def _shares(total: int, clock: Callable[[], datetime]) -> tuple[Spend, Callable[[], None]]:
    shares = {"users": total // 2, "bulk": total * 4 // 10, "tests": total // 20}
    budget = optimized.SharedBudget(
        ":memory:", total=total, shares=shares, release_at=time(21), clock=clock
    )

    def spend(kind: str, final: bool) -> bool:
        try:
            budget.spend(kind, final=final)
        except optimized.ShareSpent:
            return False
        return True

    return spend, budget.close


def _sound(expected: Outcome, result: Outcome) -> bool:
    """Neither goes over the budget, and where both answered, the answers are the same."""
    both = expected.answers.keys() & result.answers.keys()
    return (
        bool(both)
        and all(expected.answers[number] == result.answers[number] for number in both)
        and max(expected.used, result.used) <= expected.total
    )


SUITE = Suite(
    technique="reliability.budget_shares",
    variants=(
        Variant("one pool", _through(_one_pool)),
        Variant("shares and a reserve", _through(_shares)),
    ),
    datasets={"small": lambda: _day(50), "medium": lambda: _day(500), "large": lambda: _day(3000)},
    equivalent=_sound,
    observe=lambda outcome: {
        "failed_users": outcome.failed["users"],
        "failed_bulk": outcome.failed["bulk"],
        "failed_tests": outcome.failed["tests"],
        "failed_at_the_last_step": outcome.given_up_before_the_last_step,
        "units_used": outcome.used,
    },
    time_is_secondary=True,
    notes="which requests fail differs by design; the answers both gave are compared",
)
