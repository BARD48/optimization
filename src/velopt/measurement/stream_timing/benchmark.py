"""One duration against a timeline, for streams that are equally long and not equally good."""

from __future__ import annotations

import random
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.stream_timing import baseline, optimized

SECONDS = 8.0


@dataclass(frozen=True)
class Plan:
    """The pause before each item. All plans take about the same time altogether."""

    kind: str
    pauses: tuple[float, ...]


class ManualClock:
    """Moves only when a simulated stream says so."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def play(plan: Plan, clock: ManualClock) -> Iterator[int]:
    for number, pause in enumerate(plan.pauses):
        clock.now += pause
        yield number


def _plans(count: int, items: int) -> list[Plan]:
    pick, plans = random.Random(count), []
    for number in range(count):
        kind = ("steady", "late start", "standstill")[number % 3]
        pauses = [pick.uniform(0.5, 1.5) for _ in range(items)]
        if kind != "steady":
            place = 0 if kind == "late start" else pick.randrange(items // 4, items)
            pauses[place] = sum(pauses)
        scale = SECONDS / sum(pauses)
        plans.append(Plan(kind, tuple(pause * scale for pause in pauses)))
    return plans


@dataclass(frozen=True)
class Seen:
    items: int
    verdicts: tuple[str, ...]
    truth: tuple[str, ...]


def _with_total(plans: Sequence[Plan]) -> Seen:
    clock = ManualClock()
    timer = baseline.TotalTimer(clock=clock)
    items = sum(sum(1 for _ in timer.timed(play(plan, clock))) for plan in plans)
    # Slow would be all that one duration can show, and these are all equally long.
    verdicts = tuple("steady" if s < 1.5 * SECONDS else "slow" for s in timer.seconds)
    return Seen(items, verdicts, tuple(plan.kind for plan in plans))


def _with_timeline(plans: Sequence[Plan]) -> Seen:
    clock = ManualClock()
    timer = optimized.StreamTimer(clock=clock, keep=len(plans))
    items = sum(sum(1 for _ in timer.timed(play(plan, clock))) for plan in plans)
    return Seen(items, tuple(map(verdict, timer.completed)), tuple(plan.kind for plan in plans))


def verdict(timing: optimized.StreamTiming) -> str:
    """What the reader has felt: more than a quarter of the time spent in one pause."""
    if timing.first is not None and timing.first > timing.total / 4:
        return "late start"
    if timing.longest_gap is not None and timing.longest_gap > timing.total / 4:
        return "standstill"
    return "steady"


def _facts(seen: Seen) -> Mapping[str, float]:
    wrong = sum(a != b for a, b in zip(seen.verdicts, seen.truth, strict=True))
    return {"misjudged": wrong, "of": len(seen.truth)}


SUITE = Suite(
    technique="measurement.stream_timing",
    variants=(Variant("one duration", _with_total), Variant("timeline", _with_timeline)),
    datasets={
        "small": lambda: _plans(30, 200),
        "medium": lambda: _plans(150, 400),
        "large": lambda: _plans(300, 1000),
    },
    equivalent=lambda a, b: (a.items, a.truth) == (b.items, b.truth),
    observe=_facts,
    time_is_secondary=True,
    notes="misjudged: streams whose late start or standstill was not seen; the streams are "
    "simulated, so the run time is what the timers themselves cost",
)
