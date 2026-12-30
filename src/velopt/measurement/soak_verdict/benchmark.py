"""Last minus first against the robust verdict, on made-up runs whose leak is known."""

from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.soak_verdict import baseline, optimized

HOURS, TOLERANCE = 8.0, 1.0


@dataclass(frozen=True)
class Kind:
    """What a run is made of, in MiB and MiB per hour."""

    leak: float = 0.0
    noise: float = 0.0
    warmup: float = 0.0
    tooth: float = 0.0
    step: float = 0.0


KINDS = {
    "clean and flat": Kind(),
    "clean leak": Kind(leak=5),
    "warm-up, then flat": Kind(noise=1, warmup=60),
    "saw-tooth": Kind(noise=1, tooth=80),
    "leak under a saw-tooth": Kind(leak=5, noise=1, tooth=80),
    "one late step": Kind(noise=1, step=40),
}


@dataclass(frozen=True)
class Verdicts:
    leaking: dict[str, tuple[bool, ...]]
    wrong: int


def series(kind: str, count: int, seed: int) -> list[tuple[float, float]]:
    """``count`` samples over eight hours. Teeth last about 13 minutes."""
    made, pick = KINDS[kind], random.Random(f"{kind}-{seed}")
    phase, at_step = pick.random(), pick.uniform(0.3, 0.7) * HOURS
    samples = []
    for index in range(count):
        hours = HOURS * index / (count - 1)
        value = 200 + made.leak * hours + pick.gauss(0, 1) * made.noise
        value += made.warmup * min(1.0, hours / 0.5)
        value += made.tooth * ((hours * 4.7 + phase) % 1.0)
        value += made.step if hours > at_step else 0.0
        samples.append((hours * 3600, value))
    return samples


def _data(count: int, seeds: int) -> dict[str, list[list[tuple[float, float]]]]:
    return {kind: [series(kind, count, seed) for seed in range(seeds)] for kind in KINDS}


def _verdicts(found: dict[str, tuple[bool, ...]]) -> Verdicts:
    wrong = sum(
        leaking != (KINDS[kind].leak > TOLERANCE)
        for kind, answers in found.items()
        for leaking in answers
    )
    return Verdicts(found, wrong)


def _last_minus_first(data: dict[str, list[list[tuple[float, float]]]]) -> Verdicts:
    return _verdicts(
        {
            kind: tuple(baseline.grew(run, tolerance_per_hour=TOLERANCE) for run in runs)
            for kind, runs in data.items()
        }
    )


def _robust(data: dict[str, list[list[tuple[float, float]]]]) -> Verdicts:
    return _verdicts(
        {
            kind: tuple(
                optimized.assess_growth(run, tolerance_per_hour=TOLERANCE).kind == "growing"
                for run in runs
            )
            for kind, runs in data.items()
        }
    )


def right_when_clean(expected: Verdicts, result: Verdicts) -> bool:
    """Without noise, teeth or steps both must give the true answer."""
    return all(
        not any(verdicts.leaking["clean and flat"]) and all(verdicts.leaking["clean leak"])
        for verdicts in (expected, result)
    )


def _facts(verdicts: Verdicts) -> Mapping[str, float]:
    return {"wrong": verdicts.wrong, "of": sum(map(len, verdicts.leaking.values()))}


SUITE = Suite(
    technique="measurement.soak_verdict",
    variants=(Variant("last minus first", _last_minus_first), Variant("robust slope", _robust)),
    datasets={
        "small": lambda: _data(480, 5),
        "medium": lambda: _data(2_880, 10),
        "large": lambda: _data(9_600, 10),
    },
    equivalent=right_when_clean,
    observe=_facts,
    time_is_secondary=True,
    notes="wrong: runs whose known leak, or lack of one, was not recognised",
)
