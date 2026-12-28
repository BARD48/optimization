"""Arms on a made-up service that sometimes does not do what it was told."""

from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.treatment_readback.baseline import trusted_arm
from velopt.measurement.treatment_readback.optimized import verified_arm

FAULTS = ("ignored", "capped", "reset in the middle")


class Service:
    """Answers with the batch size in effect. ``fault`` says how it treats a new setting."""

    def __init__(self) -> None:
        self.batch, self.fault, self._served = 1, "", 0

    def configure(self, batch: int) -> None:
        self._served = 0
        if self.fault != "ignored":
            self.batch = min(batch, 6) if self.fault == "capped" else batch

    def serve(self) -> int:
        self._served += 1
        if self.fault == "reset in the middle" and self._served == 11:
            self.batch = 1
        return self.batch


@dataclass(frozen=True)
class Arm:
    batch: int
    fault: str
    requests: int = 20


@dataclass(frozen=True)
class Accepted:
    sound: tuple[tuple[int, int], ...]
    faulty: int


def make_arms(count: int, seed: int = 1) -> list[Arm]:
    pick = random.Random(seed)
    return [
        Arm(8 if number % 2 else 7, pick.choice(FAULTS) if number % 4 == 3 else "")
        for number in range(count)
    ]


def _trusted(arms: list[Arm]) -> Accepted:
    service, kept = Service(), []
    for arm in arms:
        service.fault = arm.fault
        with trusted_arm(arm.batch, service.configure):
            total = sum(service.serve() for _ in range(arm.requests))
        kept.append((arm, total))
    return _count(kept)


def _verified(arms: list[Arm]) -> Accepted:
    service, kept = Service(), []
    for arm in arms:
        service.fault = arm.fault
        total = 0
        with verified_arm(
            arm.batch, lambda: service.batch, apply=service.configure, min_checks=4
        ) as checked:
            for number in range(1, arm.requests + 1):
                total += service.serve()
                if number % 5 == 0:
                    checked.check()
        if checked.valid:
            kept.append((arm, total))
    return _count(kept)


def _count(kept: list[tuple[Arm, int]]) -> Accepted:
    return Accepted(
        tuple((arm.batch, total) for arm, total in kept if not arm.fault),
        sum(bool(arm.fault) for arm, _ in kept),
    )


def _facts(accepted: Accepted) -> Mapping[str, float]:
    return {"wrong_arms_accepted": accepted.faulty, "sound_arms": len(accepted.sound)}


SUITE = Suite(
    technique="measurement.treatment_readback",
    variants=(Variant("set and trust", _trusted), Variant("read back", _verified)),
    datasets={
        "small": lambda: make_arms(400),
        "medium": lambda: make_arms(4_000),
        "large": lambda: make_arms(40_000),
    },
    equivalent=lambda a, b: a.sound == b.sound,
    observe=_facts,
    time_is_secondary=True,
    notes="wrong_arms_accepted: results kept although another setting was in effect",
)
