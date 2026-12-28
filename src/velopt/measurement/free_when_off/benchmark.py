"""Records built and dropped against spans that do nothing, with tracing switched off."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.measurement.free_when_off import baseline, optimized


@dataclass(frozen=True)
class Traced:
    results: tuple[int, ...]
    records_built: int
    attributes_formatted: int


def _lines(count: int) -> list[list[str]]:
    pool = words(count + 8)
    return [pool[start : start + 8] for start in range(count)]


def _work(line: list[str]) -> int:
    return sum(map(len, line))


def _untraced(lines: list[list[str]]) -> Traced:
    return Traced(tuple([_work(line) for line in lines]), 0, 0)


def _eager(lines: list[list[str]]) -> Traced:
    tracer, results = baseline.EagerTracer(), []
    for line in lines:
        with tracer.span("measure", words=len(line), sample=" ".join(line)[:40]) as attributes:
            results.append(_work(line))
            attributes["result"] = results[-1]
    return Traced(tuple(results), tracer.built, len(lines))


def _lazy(lines: list[list[str]]) -> Traced:
    tracer, results, formatted = optimized.Tracer(), [], 0

    def sample(line: list[str]) -> str:
        nonlocal formatted
        formatted += 1
        return " ".join(line)[:40]

    for line in lines:
        with tracer.span("measure", words=len(line), sample=lambda now=line: sample(now)) as span:
            results.append(_work(line))
            span.set("result", results[-1])
    return Traced(tuple(results), 0, formatted)


def _facts(traced: Traced) -> Mapping[str, float]:
    return {
        "records_built": traced.records_built,
        "attributes_formatted": traced.attributes_formatted,
    }


SUITE = Suite(
    technique="measurement.free_when_off",
    variants=(
        Variant("build, then drop", _eager),
        Variant("free when off", _lazy),
        Variant("no trace points", _untraced),
    ),
    datasets={
        "small": lambda: _lines(1_000),
        "medium": lambda: _lines(10_000),
        "large": lambda: _lines(50_000),
    },
    equivalent=lambda a, b: a.results == b.results,
    observe=_facts,
    notes="tracing is off in all variants; 'no trace points' is the limit that cannot be passed",
)
