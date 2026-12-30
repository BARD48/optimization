"""The p95 of a service from its replicas: averaged, from merged histograms, from all values."""

from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.mergeable_histogram import baseline, optimized

SHARE, ERROR = 0.95, 0.01


@dataclass(frozen=True)
class Data:
    replicas: list[list[float]]
    truth: float


@dataclass(frozen=True)
class Answer:
    count: int
    one_replica: float
    service: float
    truth: float


def replicas(count: int, seed: int = 1) -> list[list[float]]:
    """Ten replicas: nine fast ones share the load, a slow one serves a tenth of a share."""
    pick = random.Random(seed)
    share = count * 10 // 91
    fast = [[pick.lognormvariate(-4, 0.5) for _ in range(share)] for _ in range(9)]
    return [*fast, [pick.lognormvariate(0, 0.5) for _ in range(max(1, share // 10))]]


def _data(count: int) -> Data:
    made = replicas(count)
    return Data(made, baseline.pooled_percentile(made, SHARE))


def _averaged(data: Data) -> Answer:
    return Answer(
        sum(map(len, data.replicas)),
        baseline.percentile(data.replicas[0], SHARE),
        baseline.mean_of_percentiles(data.replicas, SHARE),
        data.truth,
    )


def _merged(data: Data) -> Answer:
    histograms = []
    for values in data.replicas:
        own = optimized.Histogram(error=ERROR)
        for value in values:
            own.add(value)
        histograms.append(own)
    one = histograms[0].quantile(SHARE) or 0.0
    service = histograms[0]
    service.merge(*histograms[1:])
    return Answer(service.count, one, service.quantile(SHARE) or 0.0, data.truth)


def _pooled(data: Data) -> Answer:
    return Answer(
        sum(map(len, data.replicas)),
        baseline.percentile(data.replicas[0], SHARE),
        baseline.pooled_percentile(data.replicas, SHARE),
        data.truth,
    )


def same_for_one_replica(expected: Answer, result: Answer) -> bool:
    """All count the same data, and agree about one replica within the histogram's error."""
    return (
        expected.count == result.count
        and abs(result.one_replica / expected.one_replica - 1) <= ERROR * 1.000001
    )


def _error(answer: Answer) -> Mapping[str, float]:
    return {"error_pct": round(100 * abs(answer.service / answer.truth - 1), 2)}


SUITE = Suite(
    technique="measurement.mergeable_histogram",
    variants=(
        Variant("mean of p95", _averaged),
        Variant("merged histograms", _merged),
        Variant("all values in one place", _pooled),
    ),
    datasets={
        "small": lambda: _data(9_100),
        "medium": lambda: _data(45_500),
        "large": lambda: _data(182_000),
    },
    equivalent=same_for_one_replica,
    observe=_error,
    time_is_secondary=True,
    notes="error_pct: distance to the p95 of all values; keeping all values is exact but not small",
)
