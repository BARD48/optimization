"""A bulk job that begins on a Monday morning, on a clock that is moved by hand."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta

from velopt.bench import Suite, Variant
from velopt.concurrency.bulk_windows import baseline, optimized

PIECE = timedelta(minutes=10)
MONDAY = datetime(2030, 5, 6, 8, 0, tzinfo=UTC)
WINDOWS = (
    optimized.BulkWindow(time(20), time(6)),
    optimized.BulkWindow(time(0), time(0), days=(5, 6)),
)
Schedule = baseline.AlwaysOpen | optimized.BulkSchedule


@dataclass(frozen=True)
class Outcome:
    answers: list[int]
    busy: int
    hours: float


class _Clock:
    def __init__(self) -> None:
        self.now = MONDAY

    def __call__(self) -> datetime:
        return self.now


def _job(make: Callable[[_Clock], Schedule]) -> Callable[[int], Outcome]:
    def run(pieces: int) -> Outcome:
        clock = _Clock()
        schedule, answers, busy = make(clock), [], 0
        for piece in range(pieces):
            if not schedule.is_open():
                clock.now = schedule.next_opening() or clock.now
            busy += clock.now.weekday() < 5 and 8 <= clock.now.hour < 18
            answers.append(piece * piece)
            clock.now += PIECE
        return Outcome(answers, busy, (clock.now - MONDAY) / timedelta(hours=1))

    return run


SUITE = Suite(
    technique="concurrency.bulk_windows",
    variants=(
        Variant("whenever there is work", _job(baseline.AlwaysOpen)),
        Variant(
            "nights and weekends",
            _job(lambda clock: optimized.BulkSchedule(WINDOWS, clock=clock)),
        ),
    ),
    datasets={"small": lambda: 300, "medium": lambda: 3000, "large": lambda: 30_000},
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {
        "pieces_in_busy_hours": outcome.busy,
        "done_after_hours": round(outcome.hours, 1),
    },
    time_is_secondary=True,
    notes="a piece takes ten minutes on the simulated clock; the time shown is that of asking the "
    "schedule",
)
