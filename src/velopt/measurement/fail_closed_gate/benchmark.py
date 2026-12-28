"""Made-up results of comparisons, some of which are incomplete in one of six ways."""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.fail_closed_gate.baseline import exit_code
from velopt.measurement.fail_closed_gate.optimized import MetricLimit, decide

LIMITS = {"latency": MetricLimit(most=1.05), "recall": MetricLimit(least=0.98)}
Table = dict[str, list[float | None]]


@dataclass(frozen=True)
class Case:
    reference: Table
    candidate: Table | None
    complete: bool


@dataclass(frozen=True)
class Codes:
    complete: tuple[int, ...]
    passed_without_proof: int
    incomplete: int


def _spoil(table: Table, pick: random.Random) -> Table | None:
    way = pick.randrange(6)
    if way == 0:
        return None
    if way == 1:
        return {}
    if way == 2:
        return {"latency": table["latency"]}
    if way == 3:
        return {name: values[:2] for name, values in table.items()}
    if way == 4:
        return {name: [math.nan] * len(values) for name, values in table.items()}
    return {name: [*values[:-6], *[None] * 6] for name, values in table.items()}


def make_cases(count: int, pairs: int = 20, seed: int = 1) -> list[Case]:
    pick, cases = random.Random(seed), []
    for number in range(count):
        factor = 1.2 if pick.random() < 0.3 else 0.95
        reference: Table = {
            "latency": [pick.uniform(90, 110) for _ in range(pairs)],
            "recall": [pick.uniform(0.8, 1) for _ in range(pairs)],
        }
        candidate: Table = {
            "latency": [(value or 0) * factor for value in reference["latency"]],
            "recall": list(reference["recall"]),
        }
        complete = number % 3 != 2
        cases.append(Case(reference, candidate if complete else _spoil(candidate, pick), complete))
    return cases


def _usual(case: Case) -> int:
    return exit_code(case.reference, case.candidate, LIMITS)


def _closed(case: Case) -> int:
    return decide(case.reference, case.candidate, LIMITS).exit_code


def _all(code: Callable[[Case], int]) -> Callable[[list[Case]], Codes]:
    def run(cases: list[Case]) -> Codes:
        codes = [(case, code(case)) for case in cases]
        partial = [answer for case, answer in codes if not case.complete]
        return Codes(
            tuple(answer for case, answer in codes if case.complete),
            partial.count(0),
            len(partial),
        )

    return run


def _facts(codes: Codes) -> Mapping[str, float]:
    return {
        "passed_without_proof": codes.passed_without_proof,
        "incomplete_comparisons": codes.incomplete,
    }


SUITE = Suite(
    technique="measurement.fail_closed_gate",
    variants=(Variant("0 unless worse", _all(_usual)), Variant("pass is earned", _all(_closed))),
    datasets={
        "small": lambda: make_cases(150),
        "medium": lambda: make_cases(1_500),
        "large": lambda: make_cases(15_000),
    },
    equivalent=lambda a, b: a.complete == b.complete,
    observe=_facts,
    time_is_secondary=True,
    notes="complete comparisons must get the same exit code from both",
)
