"""Detections during output: echoes, real input, mixtures and flat signals, all made by code."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.concurrency.own_echo import baseline, optimized

FLOOR = 0.02
FRAMES = 90


@dataclass(frozen=True)
class Case:
    kind: str
    #: Whether real input is in it, and how strong against the echo.
    real: float
    sent: tuple[float, ...]
    heard: tuple[float, ...]


@dataclass(frozen=True)
class Outcome:
    #: For each case whether it went to the input side as wanted.
    wanted: list[bool]
    strengths: list[float]
    calls: int


def speech(pick: random.Random, frames: int) -> list[float]:
    """Levels that rise and fall like syllables."""
    levels: list[float] = []
    while len(levels) < frames:
        peak, length = pick.uniform(0.3, 1.0), pick.randint(4, 10)
        for step in range(length):
            shape = 1 - abs(2 * (step + 0.5) / length - 1)
            levels.append(peak * shape * pick.uniform(0.9, 1.1))
    return levels[:frames]


def case(kind: str, seed: int, strength: float = 1.0) -> Case:
    pick = random.Random(seed)
    sent = speech(pick, FRAMES)
    other = speech(random.Random(seed + 100_000), FRAMES)
    delay, gain = pick.randint(2, 20), pick.uniform(0.2, 0.7)
    heard = [
        FLOOR * pick.uniform(0.3, 1.0) + gain * (sent[n - delay] if n >= delay else 0.0)
        for n in range(FRAMES)
    ]
    heard = [level * pick.uniform(0.93, 1.07) for level in heard]
    real = 0.0
    if kind == "other":  # nothing comes back, as with headphones
        heard, real = [FLOOR * 0.5 + 0.4 * level for level in other], 1.0
    elif kind == "mixed":  # someone starts to speak over the echo
        real = strength
        start = FRAMES - 15
        for n in range(start, FRAMES):
            heard[n] += strength * gain * other[n]
    elif kind == "flat":  # a constant tone is sent and comes back
        sent = [0.5] * FRAMES
        heard = [gain * 0.5] * FRAMES
    return Case(kind, real, tuple(sent), tuple(heard))


def _cases(
    count: int, kinds: tuple[str, ...] = ("echo", "echo", "echo", "mixed", "other", "flat")
) -> list[Case]:
    strengths = (0.2, 0.5, 1.0, 2.0)
    return [
        case(kinds[n % len(kinds)], n, strengths[(n // len(kinds)) % len(strengths)])
        for n in range(count)
    ]


def _judge(item: Case) -> bool:
    return item.real > 0


def _always(cases: list[Case]) -> Outcome:
    judge = baseline.AlwaysJudge(_judge)
    wanted = [judge.wanted(item) for item in cases]
    return Outcome(wanted, [item.real for item in cases], judge.calls)


def _checked(cases: list[Case]) -> Outcome:
    judge = baseline.AlwaysJudge(_judge)
    wanted = []
    for item in cases:
        check = optimized.EchoCheck(floor=FLOOR)
        for frame, (sent, heard) in enumerate(zip(item.sent, item.heard, strict=True)):
            check.sent(frame, sent)
            check.received(frame, heard)
        is_echo = check.judge().verdict is optimized.EchoVerdict.ECHO
        wanted.append(False if is_echo else judge.wanted(item))
    return Outcome(wanted, [item.real for item in cases], judge.calls)


def _same_where_it_counts(expected: Outcome, result: Outcome) -> bool:
    """No input as strong as the echo or stronger is lost, and no echo becomes input."""
    return all(
        got == truth or 0 < strength < 1.0
        for truth, got, strength in zip(
            expected.wanted, result.wanted, expected.strengths, strict=True
        )
    )


def _observe(outcome: Outcome) -> dict[str, float]:
    return {
        "judge_calls": outcome.calls,
        "real_inputs_dropped": sum(
            1
            for strength, got in zip(outcome.strengths, outcome.wanted, strict=True)
            if strength > 0 and not got
        ),
    }


def _data(count: int, **options: tuple[str, ...]) -> Callable[[], list[Case]]:
    return lambda: _cases(count, **options)


SUITE = Suite(
    technique="concurrency.own_echo",
    variants=(Variant("judge every time", _always), Variant("echo check first", _checked)),
    datasets={
        "small": _data(24),
        "medium": _data(96),
        "large": _data(384),
        "no echo at all": _data(96, kinds=("other",)),
    },
    equivalent=_same_where_it_counts,
    observe=_observe,
    time_is_secondary=True,
    notes="judge calls spared and real input lost; without an echo the check only costs",
)
