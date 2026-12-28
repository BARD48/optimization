"""Vectors in a packed store, searched in full or through copies of one byte per component."""

from __future__ import annotations

import random
from array import array
from collections.abc import Callable
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.indexing.reduced_precision_scan import baseline
from velopt.indexing.reduced_precision_scan.optimized import NarrowIndex, exact_dot

K = 10
Hits = list[tuple[int, float]]


class Store:
    """Packed doubles, as a file would hold them, read by position. It counts what is read."""

    def __init__(self, vectors: list[list[float]]) -> None:
        self.dimensions, self.count, self.reads = len(vectors[0]), len(vectors), 0
        self.packed = b"".join(array("d", vector).tobytes() for vector in vectors)

    def read(self, numbers: list[int]) -> list[array[float]]:
        self.reads += len(numbers)
        size, found = 8 * self.dimensions, []
        for number in numbers:
            vector = array("d")
            vector.frombytes(self.packed[number * size : (number + 1) * size])
            found.append(vector)
        return found


class Case(NamedTuple):
    store: Store
    queries: list[list[float]]
    truth: list[Hits]


class Found(NamedTuple):
    answers: list[Hits]
    case: Case
    vectors_read: int
    bytes_held: int


def make(count: int, dimensions: int, queries: int = 4, groups: int = 20) -> Case:
    """Vectors scattered around a few centres, as texts on a few topics are."""
    pick = random.Random(count)
    centres = [[pick.gauss(0, 1) for _ in range(dimensions)] for _ in range(groups)]
    made = [
        [value + pick.gauss(0, 0.8) for value in centres[number % groups]]
        for number in range(count + queries)
    ]
    store, asked = Store(made[queries:]), made[:queries]
    truth = [baseline.search_all(store.read, count, query, K) for query in asked]
    return Case(store, asked, truth)


def recall(found: Found) -> float:
    """The share of the true neighbours that were returned."""
    hits = [
        len({number for number, _ in answer} & {number for number, _ in truth})
        for answer, truth in zip(found.answers, found.case.truth, strict=True)
    ]
    return sum(hits) / sum(map(len, found.case.truth))


def _all(case: Case) -> Found:
    store, before = case.store, case.store.reads
    answers = [baseline.search_all(store.read, store.count, query, K) for query in case.queries]
    return Found(answers, case, store.reads - before, 0)


def _narrow(pool: int) -> dict[str, Callable[..., Any]]:
    """The index is built in the set-up; only the searches are timed."""

    def setup(case: Case) -> tuple[NarrowIndex, Case]:
        index = NarrowIndex(case.store.dimensions, case.store.read)
        for number in range(case.store.count):
            index.add(case.store.read([number])[0])
        return index, case

    def run(prepared: tuple[NarrowIndex, Case]) -> Found:
        index, case = prepared
        before = case.store.reads
        answers = [index.search(query, K, pool=pool) for query in case.queries]
        held = case.store.count * case.store.dimensions
        return Found(answers, case, case.store.reads - before, held)

    return {"run": run, "setup": setup}


def exact_and_ordered(expected: Found, result: Found) -> bool:
    """Perhaps not every true neighbour, but each score is exact and the order is right."""
    case = result.case
    return len(expected.answers) == len(result.answers) and all(
        len(answer) == K
        and answer == sorted(answer, key=lambda pair: (-pair[1], pair[0]))
        and all(score == exact_dot(query, case.store.read([number])[0]) for number, score in answer)
        for query, answer in zip(case.queries, result.answers, strict=True)
    )


SUITE = Suite(
    technique="indexing.reduced_precision_scan",
    variants=(
        Variant("exact scan of the store", _all),
        Variant("narrow, pool of 20", **_narrow(20)),
        Variant("narrow, pool of 40", **_narrow(40)),
    ),
    datasets={
        "small": lambda: make(300, 96),
        "medium": lambda: make(2_000, 256),
        "large": lambda: make(6_000, 256),
    },
    equivalent=exact_and_ordered,
    observe=lambda found: {
        "recall": recall(found),
        "vectors_read": found.vectors_read,
        "bytes_held": found.bytes_held,
    },
    notes="the store is bytes in memory; from a file or a network each read costs more",
)
