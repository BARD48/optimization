"""A rare and failing kind of case: uniform sample against a sample per stratum, same budget."""

from __future__ import annotations

from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.stratified_estimate import baseline, optimized
from velopt.measurement.stratified_estimate.example import pages

PER_STRATUM = 150


@dataclass(frozen=True)
class Estimate:
    rate: float
    measured: int
    rare_measured: int


@dataclass(frozen=True)
class Population:
    strata: dict[str, list[bool]]
    everything: list[tuple[str, bool]]


def population(count: int) -> Population:
    strata = pages(count)
    return Population(strata, [(name, hit) for name, hits in strata.items() for hit in hits])


def _uniform(data: Population) -> Estimate:
    seen: list[str] = []

    def measure(case: tuple[str, bool]) -> bool:
        seen.append(case[0])
        return case[1]

    result = baseline.uniform_rate(data.everything, measure, sample=2 * PER_STRATUM)
    return Estimate(result.rate, result.measured, seen.count("scan"))


def _stratified(data: Population) -> Estimate:
    result = optimized.stratified_rate(data.strata, bool, per_stratum=PER_STRATUM)
    return Estimate(result.rate, result.measured, result.strata["scan"].drawn)


SUITE = Suite(
    technique="measurement.stratified_estimate",
    variants=(Variant("uniform sample", _uniform), Variant("stratified", _stratified)),
    datasets={
        "small": lambda: population(10_000),
        "medium": lambda: population(100_000),
        "large": lambda: population(1_000_000),
    },
    equivalent=lambda a, b: a.measured == b.measured and abs(a.rate - b.rate) < 0.04,
    observe=lambda estimate: {
        "rare_cases_measured": estimate.rare_measured,
        "rate_pct": round(100 * estimate.rate, 2),
    },
    time_is_secondary=True,
    notes="same number of cases measured; the rare kind is 2 in 100",
)
