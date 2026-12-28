"""An exact scan against candidates by sign bits, with the share of true neighbours found."""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import Any, NamedTuple

from experiments.vectors.binary_rescore import baseline, optimized
from velopt.bench import Suite, Variant

K = 10
Answer = list[tuple[int, float]]


class Case(NamedTuple):
    vectors: list[list[float]]
    queries: list[list[float]]
    truth: list[set[int]]


class Found(NamedTuple):
    answers: list[Answer]
    case: Case


def grouped(count: int, dims: int, groups: int = 20, queries: int = 5) -> Case:
    """Vectors scattered around a few centres, as texts on a few topics are."""
    pick = random.Random(count)
    centres = [[pick.gauss(0, 1) for _ in range(dims)] for _ in range(groups)]
    made = [
        [value + pick.gauss(0, 0.8) for value in centres[number % groups]]
        for number in range(count + queries)
    ]
    vectors, asked = made[queries:], made[:queries]
    truth = [{at for at, _ in baseline.search(vectors, query, K)} for query in asked]
    return Case(vectors, asked, truth)


def recall(found: Found) -> float:
    """The share of the true neighbours that were returned."""
    hits = [
        len({at for at, _ in answer} & truth)
        for answer, truth in zip(found.answers, found.case.truth, strict=True)
    ]
    return sum(hits) / (K * len(hits))


def _exact(case: Case) -> Found:
    return Found([baseline.search(case.vectors, query, K) for query in case.queries], case)


def _by_signs(pool: int) -> dict[str, Callable[..., Any]]:
    """The index is built once, in the set-up: only the searches are timed."""

    def run(prepared: tuple[optimized.SignIndex, Case]) -> Found:
        index, case = prepared
        return Found([index.search(query, K, pool=pool) for query in case.queries], case)

    return {"run": run, "setup": lambda case: (optimized.SignIndex(case.vectors), case)}


def _true_scores(expected: Found, result: Found) -> bool:
    """Not the same neighbours, but each one returned has its exact score, best first."""
    case = result.case
    return len(expected.answers) == len(result.answers) and all(
        len(answer) == K
        and answer == sorted(answer, key=lambda pair: (-pair[1], pair[0]))
        and all(score == optimized.exact_score(query, case.vectors[at]) for at, score in answer)
        for query, answer in zip(case.queries, result.answers, strict=True)
    )


SUITE = Suite(
    technique="vectors.binary_rescore",
    variants=(
        Variant("exact scan", _exact),
        Variant("signs, pool of 20", **_by_signs(20)),
        Variant("signs, pool of 100", **_by_signs(100)),
    ),
    datasets={
        "small": lambda: grouped(400, 64),
        "medium": lambda: grouped(3000, 128),
        "large": lambda: grouped(8000, 256),
    },
    equivalent=_true_scores,
    observe=lambda found: {"recall": recall(found)},
    notes="recall is the share of the ten true neighbours found; the time alone says nothing",
)
