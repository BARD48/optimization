"""A text classifier: load it and classify a few texts, and classify with a loaded one."""

from __future__ import annotations

import random
from collections.abc import Callable
from functools import partial
from itertools import pairwise
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.indexing.sparse_model.baseline import DictLinear
from velopt.indexing.sparse_model.optimized import SparseLinear


class Data(NamedTuple):
    weights: dict[str, float]
    texts: list[list[str]]


class Ready(NamedTuple):
    model: Any  #: the stored bytes, or the loaded model
    texts: list[list[str]]
    size: int


class Result(NamedTuple):
    scores: list[float]
    file_bytes: int


def _data(count: int) -> Data:
    """Weights for ``count`` words and pairs of words, and ten texts of thirty features."""
    pick = random.Random(count)
    pool = words(count * 2, seed=count)
    names = sorted({*pool, *(f"{a} {b}" for a, b in pairwise(pool))})[:count]
    weights = {name: pick.gauss(0, 1) for name in names}
    return Data(
        weights, [[*pick.choices(names, k=20), *pick.choices(pool, k=10)] for _ in range(10)]
    )


def _stored(kind: Callable[[dict[str, float], float], Any], data: Data) -> Ready:
    packed = kind(data.weights, -0.25).to_bytes()
    return Ready(packed, data.texts, len(packed))


def _loaded(kind: Callable[[dict[str, float], float], Any], data: Data) -> Ready:
    model = kind(data.weights, -0.25)
    return Ready(model, data.texts, len(model.to_bytes()))


def _load_and_score(kind: Any, ready: Ready) -> Result:
    model = kind.from_bytes(ready.model)
    return Result([model.score(text) for text in ready.texts], ready.size)


def _score(ready: Ready) -> Result:
    return Result([ready.model.score(text) for text in ready.texts], ready.size)


SUITE = Suite(
    technique="indexing.sparse_model",
    variants=(
        Variant(
            "dict from JSON, load and score",
            partial(_load_and_score, DictLinear),
            setup=partial(_stored, DictLinear),
        ),
        Variant(
            "typed arrays, load and score",
            partial(_load_and_score, SparseLinear),
            setup=partial(_stored, SparseLinear.from_weights),
        ),
        Variant("dict, score only", _score, setup=partial(_loaded, DictLinear)),
        Variant(
            "typed arrays, score only", _score, setup=partial(_loaded, SparseLinear.from_weights)
        ),
    ),
    datasets={
        "small": partial(_data, 5_000),
        "medium": partial(_data, 50_000),
        "large": partial(_data, 200_000),
    },
    equivalent=lambda expected, result: expected.scores == result.scores,
    observe=lambda result: {"file_bytes": result.file_bytes},
    notes="compare the two loading variants, and the two that only score; ten texts a run",
)
