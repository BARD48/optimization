"""Many documents are found, a few of them are ever asked for."""

from __future__ import annotations

import hashlib
import random
from collections.abc import Callable, Hashable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.caching.process_on_first_need import baseline, optimized

#: the titles found, and the requests made afterwards
Work = tuple[list[str], list[list[int]]]


@dataclass(frozen=True)
class Outcome:
    answers: list[list[str]]
    processed: int


def _work(found: int) -> Work:
    pick = random.Random(found)
    titles = [f"document {n}" for n in range(found)]
    popular = pick.sample(range(found), found // 20)
    requests = [pick.choices(popular, k=3) for _ in range(found // 10)]
    return titles, requests


def _full(item: Hashable, title: str) -> str:
    """The costly part: a few thousand rounds of hashing."""
    return hashlib.pbkdf2_hmac("sha256", title.encode(), b"full", 1000).hex()


def _run(lazy: bool) -> Callable[[Work], Outcome]:
    def run(work: Work) -> Outcome:
        titles, requests = work
        processed = 0

        def process(item: Hashable, title: str) -> str:
            nonlocal processed
            processed += 1
            return _full(item, title)

        store: Any = optimized.OnNeed(process, workers=1) if lazy else baseline.ProcessAll(process)
        for number, title in enumerate(titles):
            store.discover(number, title)
        options = {"max_wait": 60.0} if lazy else {}
        answers = [[view.result for view in store.get(ask, **options)] for ask in requests]
        if lazy:
            store.close()
        return Outcome(answers, processed)

    return run


SUITE = Suite(
    technique="caching.process_on_first_need",
    variants=(Variant("process all", _run(False)), Variant("on first need", _run(True))),
    datasets={
        "small": lambda: _work(100),
        "medium": lambda: _work(400),
        "large": lambda: _work(1000),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {"items_processed": outcome.processed},
    notes="one request in ten items found, all of them for one item in twenty",
)
