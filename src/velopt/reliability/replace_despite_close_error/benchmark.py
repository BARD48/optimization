"""Jobs on a helper that is renewed every few uses and sometimes cannot be closed."""

from __future__ import annotations

from dataclasses import dataclass
from operator import methodcaller

from velopt.bench import Suite, Variant
from velopt.reliability.replace_despite_close_error import RenewingHelper
from velopt.reliability.replace_despite_close_error.baseline import CloseThenOpen

USES = 5


@dataclass(frozen=True)
class Outcome:
    answers: list[int | None]
    opened: int


class _Helper:
    """Every third helper cannot be closed."""

    made = 0

    def __init__(self) -> None:
        _Helper.made += 1
        self.number = _Helper.made
        self.table = bytes(4096)

    def work(self, job: int) -> int:
        return job * 31 % 1009

    def close(self) -> None:
        if self.number % 3 == 0:
            raise OSError("broken pipe")


def _drive(helper: CloseThenOpen | RenewingHelper, jobs: int) -> Outcome:
    answers: list[int | None] = []
    for job in range(jobs):
        try:
            answers.append(helper.call(methodcaller("work", job)))
        except OSError:
            answers.append(None)
    return Outcome(answers, helper.opened)


def _close_then_open(jobs: int) -> Outcome:
    _Helper.made = 0
    return _drive(CloseThenOpen(_Helper, _Helper.close, max_uses=USES), jobs)


def _renewing(jobs: int) -> Outcome:
    _Helper.made = 0
    helper = RenewingHelper(_Helper, _Helper.close, max_uses=USES)
    outcome = _drive(helper, jobs)
    try:
        return outcome
    finally:
        helper.close()


def _same(expected: Outcome, result: Outcome) -> bool:
    pairs = zip(expected.answers, result.answers, strict=True)
    return all(old is None or old == new for old, new in pairs)


SUITE = Suite(
    technique="reliability.replace_despite_close_error",
    variants=(Variant("close, then open", _close_then_open), Variant("detach first", _renewing)),
    datasets={"small": lambda: 60, "medium": lambda: 500, "large": lambda: 2_000},
    equivalent=_same,
    observe=lambda o: {
        "jobs_answered": sum(a is not None for a in o.answers),
        "helpers_opened": o.opened,
    },
    time_is_secondary=True,
    notes="closing in a thread of its own costs a thread start per renewal",
)
