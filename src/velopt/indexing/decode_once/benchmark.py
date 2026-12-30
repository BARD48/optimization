"""Compressed records with many weights each, scored against a query of eight terms."""

from __future__ import annotations

import json
import random
import zlib
from collections.abc import Callable
from functools import partial
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.indexing.decode_once import baseline, optimized


class Data(NamedTuple):
    query: dict[str, float]
    candidates: list[tuple[int, bytes]]


class Scored(NamedTuple):
    scores: list[tuple[int, float]]
    decodes: int


def _data(count: int, width: int = 150) -> Data:
    pick = random.Random(count)
    pool = sorted(set(words(20_000)))
    candidates = [
        (
            number,
            zlib.compress(
                json.dumps(
                    {term: round(pick.random(), 4) for term in pick.sample(pool, width)}
                ).encode()
            ),
        )
        for number in range(count)
    ]
    return Data({term: pick.random() for term in pick.sample(pool, 8)}, candidates)


def _run(score: Callable[..., list[tuple[int, float]]], data: Data) -> Scored:
    decodes = 0

    def decode(packed: bytes) -> Any:
        nonlocal decodes
        decodes += 1
        return json.loads(zlib.decompress(packed))

    scores = score(data.query, data.candidates, decode)
    return Scored(scores, decodes)


SUITE = Suite(
    technique="indexing.decode_once",
    variants=(
        Variant("decode for each term", partial(_run, baseline.score_each_term)),
        Variant("decode once", partial(_run, optimized.score_decoded)),
    ),
    datasets={
        "small": partial(_data, 15),
        "medium": partial(_data, 100),
        "large": partial(_data, 250),
    },
    equivalent=lambda expected, result: expected.scores == result.scores,
    observe=lambda scored: {"decodes": scored.decodes},
    notes="150 weights a record, eight terms a query",
)
