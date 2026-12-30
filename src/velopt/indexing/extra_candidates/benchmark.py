"""Shortened questions, some of which have lost the word that matters."""

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Callable, Sequence
from typing import NamedTuple

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.indexing.extra_candidates import baseline
from velopt.indexing.extra_candidates.optimized import fused_search

KEEP, LIMIT = 10, 30


class Request(NamedTuple):
    short: str
    original: str
    wanted: int  # the document that answers the question


class Collection(NamedTuple):
    documents: list[Counter[str]]
    holders: dict[str, list[int]]
    requests: list[Request]
    certain: list[set[int]]  # for each request, the best candidates of its short wording


class Outcome(NamedTuple):
    found: list[bool]  # for each request, whether the wanted document is among the candidates
    kept: list[bool]  # and whether the certain ones are
    scans: int
    scored: int


def make(documents: int, requests: int, seed: int = 1) -> Collection:
    """Each wanted document has a name of its own. Half of the short questions left it out."""
    pick = random.Random(seed)
    pool = words(documents * 40, seed)
    counted = [Counter(pool[n * 40 : (n + 1) * 40]) for n in range(documents)]
    asked = []
    for number in range(requests):
        wanted, name = pick.randrange(documents), f"name{number}"
        counted[wanted][name] += 1
        common = pick.sample(pool[:400], 3)
        complete = " ".join(["please", *common, name])
        asked.append(Request(" ".join(common) if number % 2 else complete, complete, wanted))
    holders: dict[str, list[int]] = {}
    for number, counts in enumerate(counted):
        for word in counts:
            holders.setdefault(word, []).append(number)
    engine = Engine(Collection(counted, holders, asked, []))
    certain = [
        set(baseline.ranked([engine.scan(request.short), engine.lookup(request.short)], KEEP))
        for request in asked
    ]
    return Collection(counted, holders, asked, certain)


class Engine:
    """Three sources and a final score that count how much they are used."""

    def __init__(self, collection: Collection) -> None:
        self.collection, self.scans, self.scored = collection, 0, 0

    def scan(self, text: str) -> list[int]:
        """The costly source: looks at every document."""
        self.scans += 1
        wanted = text.split()
        points = [
            sum(counts[word] for word in wanted if word in counts)
            for counts in self.collection.documents
        ]
        best = sorted(range(len(points)), key=lambda number: (-points[number], number))
        return [number for number in best[:LIMIT] if points[number]]

    def lookup(self, text: str) -> list[int]:
        """The cheap source: the documents that hold the rarest words of the text."""
        lists = [self.collection.holders.get(word, []) for word in text.split()]
        return [number for one in sorted(lists, key=len) for number in one][:LIMIT]

    def score(self, candidates: Sequence[int], original: str) -> list[float]:
        self.scored += len(candidates)
        wanted = original.split()
        return [
            sum(1 / len(self.collection.holders[w]) for w in wanted if w in counts)
            + sum(count * count for count in counts.values()) * 1e-9
            for counts in (self.collection.documents[number] for number in candidates)
        ]


def _twice(engine: Engine, request: Request) -> list[int]:
    hits = baseline.search_twice(
        request.short,
        [engine.scan, engine.lookup],
        lambda candidates: engine.score(candidates, request.original),
        other=request.original,
        limit=LIMIT,
    )
    return [candidate for candidate, _ in hits]


def _once(engine: Engine, request: Request) -> list[int]:
    found = fused_search(
        request.short,
        [engine.scan, engine.lookup],
        other=request.original,
        extra=engine.lookup,
        ignore={"please"},
        keep=KEEP,
        limit=LIMIT,
    )
    engine.score(found.candidates, request.original)
    return found.candidates


def _with(search: Callable[[Engine, Request], list[int]]) -> Callable[[Collection], Outcome]:
    def run(collection: Collection) -> Outcome:
        engine = Engine(collection)
        found, kept = [], []
        for request, certain in zip(collection.requests, collection.certain, strict=True):
            candidates = set(search(engine, request))
            found.append(request.wanted in candidates)
            kept.append(certain <= candidates)
        return Outcome(found, kept, engine.scans, engine.scored)

    return run


SUITE = Suite(
    technique="indexing.extra_candidates",
    variants=(
        Variant("two searches", _with(_twice)),
        Variant("one extra list", _with(_once)),
    ),
    datasets={
        "small": lambda: make(300, 6),
        "medium": lambda: make(2_000, 20),
        "large": lambda: make(8_000, 30),
    },
    equivalent=lambda expected, result: expected[:2] == result[:2],
    observe=lambda outcome: {
        "wanted_found": sum(outcome.found),
        "full_scans": outcome.scans,
        "candidates_scored": outcome.scored,
    },
    notes="both ways find the same wanted documents and all of the best ones for the short wording",
)
