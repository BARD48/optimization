"""Made-up comparisons with a known effect, half of them on a machine whose speed drifts."""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.unchanged_control.baseline import raw_ratio
from velopt.measurement.unchanged_control.optimized import ControlledWindow, adjusted_ratio

Arm = list[ControlledWindow]


@dataclass(frozen=True)
class Trial:
    before: Arm
    after: Arm
    effect: str
    steady: bool


@dataclass(frozen=True)
class Verdicts:
    steady: tuple[str, ...]
    wrong_while_drifting: int
    drifting: int


def verdict(ratio: float | None) -> str:
    if ratio is None:
        return "none"
    return "faster" if ratio < 0.95 else "slower" if ratio > 1.05 else "same"


def make_trials(count: int, windows: int = 12, seed: int = 1) -> list[Trial]:
    pick, trials = random.Random(seed), []
    for number in range(count):
        effect, factor = pick.choice((("faster", 0.85), ("same", 1.0), ("slower", 1.15)))
        steady = number % 2 == 0
        slope = 0.0 if steady else pick.choice((-0.25, 0.35))
        arms: list[Arm] = [[], []]
        for window in range(2 * windows):
            speed = 1 + slope * window / (2 * windows)
            arm = window // windows
            cost = 100 * (factor if arm else 1) * speed * pick.uniform(0.99, 1.01)
            arms[arm].append(ControlledWindow(cost, 20 * speed * pick.uniform(0.99, 1.01)))
        trials.append(Trial(arms[0], arms[1], effect, steady))
    return trials


def _judge(ratio: Callable[[Arm, Arm], float | None]) -> Callable[[list[Trial]], Verdicts]:
    def run(trials: list[Trial]) -> Verdicts:
        said = [(trial, verdict(ratio(trial.before, trial.after))) for trial in trials]
        drifting = [(t, answer) for t, answer in said if not t.steady]
        return Verdicts(
            tuple(answer for t, answer in said if t.steady),
            sum(answer != t.effect for t, answer in drifting),
            len(drifting),
        )

    return run


def _facts(verdicts: Verdicts) -> Mapping[str, float]:
    return {
        "wrong_verdicts": verdicts.wrong_while_drifting,
        "comparisons_with_drift": verdicts.drifting,
    }


SUITE = Suite(
    technique="measurement.unchanged_control",
    variants=(
        Variant("raw ratio", _judge(raw_ratio)),
        Variant("adjusted ratio", _judge(lambda a, b: adjusted_ratio(a, b).ratio)),
    ),
    datasets={
        "small": lambda: make_trials(60),
        "medium": lambda: make_trials(600),
        "large": lambda: make_trials(6_000),
    },
    equivalent=lambda a, b: a.steady == b.steady,
    observe=_facts,
    time_is_secondary=True,
    notes="on a steady machine both must give the same verdicts; wrong_verdicts is under drift",
)
