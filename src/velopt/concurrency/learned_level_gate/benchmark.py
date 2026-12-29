"""A main source that starts softly, weak background bursts and pauses, all made by code."""

from __future__ import annotations

import itertools
import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.concurrency.learned_level_gate import baseline, optimized

PAUSE = 30
#: The first utterances, from which the gate learns. Nothing is counted in them.
WARM_UP = 4


@dataclass(frozen=True)
class Utterance:
    start: int
    frames: int
    wanted: bool


@dataclass(frozen=True)
class Sequence_:
    levels: tuple[float, ...]
    utterances: tuple[Utterance, ...]


@dataclass(frozen=True)
class Outcome:
    ordered: bool
    lost_first: int
    lost: int
    background_starts: int
    delay: int


def make(
    count: int, *, background: bool = True, weaker_after: int | None = None, seed: int = 1
) -> Sequence_:
    """``count`` utterances of the main source; after ``weaker_after`` it is four times weaker."""
    pick = random.Random(seed)
    levels: list[float] = []
    utterances: list[Utterance] = []

    def noise(frames: int) -> None:
        levels.extend(pick.uniform(0.005, 0.015) for _ in range(frames))

    def utter(peak: float, frames: int, wanted: bool) -> None:
        utterances.append(Utterance(len(levels), frames, wanted))
        for n in range(frames):
            ramp = min(1.0, 0.4 + 0.2 * n)  # a soft start
            levels.append(peak * ramp * pick.uniform(0.8, 1.2))

    for number in range(count):
        noise(PAUSE)
        weak = weaker_after is not None and number >= weaker_after
        utter(0.15 if weak else 0.6, pick.randint(20, 40), True)
        if background and number >= WARM_UP and pick.random() < 0.7:
            noise(PAUSE)
            utter(pick.uniform(0.08, 0.14), pick.randint(10, 30), False)
    noise(PAUSE)
    return Sequence_(tuple(levels), tuple(utterances))


def _run(build: Callable[[], Any]) -> Callable[[Sequence_], Outcome]:
    def run(data: Sequence_) -> Outcome:
        gate = build()
        came: dict[int, int] = {}
        order: list[int] = []
        for now, level in enumerate(data.levels):
            for frame in gate.push(level, now):
                order.append(frame)
                came[frame] = now
        lost_first = lost = starts = 0
        for utterance in data.utterances[WARM_UP:]:
            frames = range(utterance.start, utterance.start + utterance.frames)
            if utterance.wanted:
                lost += sum(frame not in came for frame in frames)
                for frame in frames:
                    if frame in came:
                        break
                    lost_first += 1
            else:
                starts += any(frame in came for frame in frames)
        delay = max((now - frame for frame, now in came.items()), default=0)
        ordered = all(a < b for a, b in itertools.pairwise(order))
        return Outcome(ordered, lost_first, lost, starts, delay)

    return run


def _data(count: int, **options: Any) -> Callable[[], Sequence_]:
    return lambda: make(count, **options)


SUITE = Suite(
    technique="concurrency.learned_level_gate",
    variants=(
        Variant("fixed, low", _run(lambda: baseline.FixedGate(threshold=0.04))),
        Variant("fixed, high", _run(lambda: baseline.FixedGate(threshold=0.2))),
        Variant("learned level", _run(lambda: optimized.LevelGate(quiet=0.03))),
    ),
    datasets={
        "small": _data(20),
        "medium": _data(100),
        "large": _data(500),
        "the source gets weaker": _data(100, weaker_after=50),
        "one source, no background": _data(100, background=False),
    },
    # They pass different frames on purpose; each frame at most once and in order.
    equivalent=lambda expected, result: expected.ordered and result.ordered,
    observe=lambda outcome: {
        "lost_first_frames": outcome.lost_first,
        "lost_frames": outcome.lost,
        "background_starts": outcome.background_starts,
        "delay_frames": outcome.delay,
    },
    time_is_secondary=True,
    notes="frames of the main source lost, background runs let through, greatest delay",
)
