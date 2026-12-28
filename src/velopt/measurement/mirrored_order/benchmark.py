"""One block after the other against mirrored pairs, on a machine that slows down as it runs."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.mirrored_order import baseline, optimized

TRUE_RATIO = 0.9


class Machine:
    """Every run costs what it is said to cost, plus a drift that grows from run to run."""

    def __init__(self, drift: float) -> None:
        self.drift, self.done = drift, 0

    def runs(self, cost: float) -> Callable[[], float]:
        def run() -> float:
            self.done += 1
            return cost + self.drift * self.done

        return run


@dataclass(frozen=True)
class Answers:
    steady: float
    drifting: float
    expected_when_drifting: float


def _rounds(rounds: int) -> dict[str, float]:
    # Over the whole comparison the machine becomes half as slow again.
    return {"rounds": rounds, "drift": 0.5 / (4 * rounds)}


def _truth(data: Mapping[str, float]) -> float:
    """The drift is part of both costs, so the true ratio is taken in the middle of the runs."""
    middle = data["drift"] * (4 * data["rounds"] + 3) / 2
    return (TRUE_RATIO + middle) / (1 + middle)


def _blocks(data: Mapping[str, float]) -> Answers:
    found = []
    for drift in (0.0, data["drift"]):
        machine = Machine(drift)
        variants = {"A": machine.runs(1.0), "B": machine.runs(TRUE_RATIO)}
        found.append(baseline.compare(variants, rounds=int(data["rounds"]))["B"])
    return Answers(found[0], found[1], _truth(data))


def _mirrored(data: Mapping[str, float]) -> Answers:
    found = []
    for drift in (0.0, data["drift"]):
        machine = Machine(drift)
        variants = {"A": machine.runs(1.0), "B": machine.runs(TRUE_RATIO)}
        found.append(optimized.compare(variants, rounds=int(data["rounds"])).ratio("B"))
    return Answers(found[0], found[1], _truth(data))


def right_without_drift(expected: Answers, result: Answers) -> bool:
    """On a steady machine the order cannot matter: both must find the true ratio."""
    return all(abs(answers.steady - TRUE_RATIO) < 1e-9 for answers in (expected, result))


SUITE = Suite(
    technique="measurement.mirrored_order",
    variants=(Variant("all A, then all B", _blocks), Variant("mirrored pairs", _mirrored)),
    datasets={
        "small": lambda: _rounds(500),
        "medium": lambda: _rounds(5_000),
        "large": lambda: _rounds(50_000),
    },
    equivalent=right_without_drift,
    observe=lambda answers: {
        "error_pct": round(
            100 * abs(answers.drifting / answers.expected_when_drifting - 1),
            2,
        )
    },
    time_is_secondary=True,
    notes="error_pct: distance to the true ratio while the machine slows down; costs are simulated",
)
