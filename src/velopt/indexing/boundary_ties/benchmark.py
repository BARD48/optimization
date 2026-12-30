"""The same search again and again, while the source returns equal scores in changing order."""

from __future__ import annotations

import random
from collections.abc import Callable
from operator import itemgetter
from typing import NamedTuple

from velopt.bench import Suite, Variant
from velopt.indexing.boundary_ties import baseline
from velopt.indexing.boundary_ties.optimized import StableTop, top_k_with_ties

K = 25
Row = tuple[float, int]


class Outcome(NamedTuple):
    answers: list[StableTop[Row]]


def make(rows: int, runs: int = 8) -> list[list[Row]]:
    """Coarse scores, so that some rows tie at the cut. Each run has its own order among them."""
    pick = random.Random(rows)
    scores = [round(pick.random(), 2) for _ in range(rows)]
    orders = []
    for _ in range(runs):
        table = [(score, number) for number, score in enumerate(scores)]
        pick.shuffle(table)
        table.sort(key=itemgetter(0), reverse=True)  # stable: equal scores stay shuffled
        orders.append(table)
    return orders


def _with(search: Callable[..., StableTop[Row]]) -> Callable[[list[list[Row]]], Outcome]:
    def run(orders: list[list[Row]]) -> Outcome:
        return Outcome(
            [search(iter(rows), K, score=itemgetter(0), key=itemgetter(1)) for rows in orders]
        )

    return run


def _same_scores(expected: Outcome, result: Outcome) -> bool:
    """Whichever members of a tie are chosen, the scores in the answer are the same."""
    return [[score for score, _ in one.rows] for one in expected.answers] == [
        [score for score, _ in one.rows] for one in result.answers
    ]


SUITE = Suite(
    technique="indexing.boundary_ties",
    variants=(
        Variant("cut at k", _with(baseline.cut_at_k)),
        Variant("order everything", _with(baseline.order_everything)),
        Variant("read on through the tie", _with(top_k_with_ties)),
    ),
    datasets={
        "small": lambda: make(2_000),
        "medium": lambda: make(15_000),
        "large": lambda: make(60_000),
    },
    equivalent=_same_scores,
    observe=lambda outcome: {
        "different_answers": len({tuple(one.rows) for one in outcome.answers}),
        "rows_read": sum(one.read for one in outcome.answers),
    },
    time_is_secondary=True,
    notes="eight equal searches; more than one different answer means that chance decides",
)
