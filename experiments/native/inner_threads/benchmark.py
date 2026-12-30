"""Threads of the callers against threads inside the call, with idle and with busy cores."""

from __future__ import annotations

from array import array
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from experiments.native.inner_threads import baseline, optimized
from velopt.bench import Suite, Variant
from velopt.bench.data import vectors

THREADS = 4

#: Matrix, query, and how many callers ask at the same time.
Case = tuple[memoryview, memoryview, int]
Answers = list[list[float]]


def _case(rows: int, width: int, callers: int) -> Case:
    # Rows repeat, so that large matrices are quick to make. Views of bytes free the lock.
    some = array("d", (value for row in vectors(min(rows, 500), width) for value in row)).tobytes()
    packed = (some * (rows // 500 + 1))[: rows * width * 8]
    query = array("d", vectors(1, width, seed=2)[0]).tobytes()
    return memoryview(packed).cast("d"), memoryview(query).cast("d"), callers


def _asked_by_all(
    one: Callable[[memoryview, memoryview], list[float]],
) -> Callable[[Case], Answers]:
    def run(case: Case) -> Answers:
        matrix, query, callers = case
        if callers == 1:
            return [one(matrix, query)]
        with ThreadPoolExecutor(callers) as pool:
            return list(pool.map(one, [matrix] * callers, [query] * callers))

    return run


def _one_thread(matrix: memoryview, query: memoryview) -> list[float]:
    return optimized.dot_many_threads(matrix, query)


def _outer(matrix: memoryview, query: memoryview) -> list[float]:
    return baseline.dot_many(matrix, query, threads=THREADS)


def _inner(matrix: memoryview, query: memoryview) -> list[float]:
    return optimized.dot_many_threads(matrix, query, threads=THREADS)


def _no_extension() -> str | None:
    if optimized._native is not None:
        return None
    return "the compiled extension velopt._native is not installed"


SUITE = Suite(
    technique="native.inner_threads",
    variants=(
        Variant("one thread per request", _asked_by_all(_one_thread)),
        Variant("caller splits the rows", _asked_by_all(_outer), unavailable=_no_extension),
        Variant("threads inside the call", _asked_by_all(_inner), unavailable=_no_extension),
    ),
    datasets={
        "small": lambda: _case(500, 128, 1),
        "medium": lambda: _case(5000, 256, 1),
        "large": lambda: _case(20_000, 256, 1),
        "busy": lambda: _case(5000, 256, 8),
    },
    notes="four threads for each request; in 'busy', eight callers ask at the same time",
)
