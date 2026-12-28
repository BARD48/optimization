"""A document that is processed again after each small edit, paragraph by paragraph."""

from __future__ import annotations

import hashlib
import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.caching.batch_reuse import compute_missing
from velopt.caching.batch_reuse.baseline import compute_all

Batch = list[str]
Apply = Callable[[Batch, Callable[[Batch], Batch], dict[bytes, str]], Batch]


@dataclass(frozen=True)
class Outcome:
    results: list[list[str]]
    computed: int


def _expensive(paragraph: str) -> str:
    """Stands for a call to a model."""
    return hashlib.pbkdf2_hmac("sha256", paragraph.encode(), b"model-1", 50).hex()


def _run(apply: Apply) -> Callable[[list[Batch]], Outcome]:
    def run(versions: list[Batch]) -> Outcome:
        computed = 0
        store: dict[bytes, str] = {}

        def compute(batch: Batch) -> Batch:
            nonlocal computed
            computed += len(batch)
            return [_expensive(paragraph) for paragraph in batch]

        return Outcome([apply(version, compute, store) for version in versions], computed)

    return run


def versions(paragraphs: int, edits: int, seed: int = 1) -> list[Batch]:
    """One paragraph changes from version to version; every tenth one is a repeated heading."""
    pick = random.Random(seed)
    current = [
        "Remarks" if number % 10 == 0 else text(40, seed=number) for number in range(paragraphs)
    ]
    result = [current]
    for edit in range(edits):
        current = list(current)
        current[pick.randrange(paragraphs)] = text(40, seed=1000 + edit)
        result.append(current)
    return result


SUITE = Suite(
    technique="caching.batch_reuse",
    variants=(
        Variant("whole batch", _run(lambda batch, compute, store: compute_all(batch, compute))),
        Variant(
            "missing items",
            _run(
                lambda batch, compute, store: compute_missing(
                    batch,
                    compute,
                    store=store,
                    key=lambda paragraph: hashlib.sha256(paragraph.encode()).digest(),
                )
            ),
        ),
    ),
    datasets={
        "small": lambda: versions(20, 5),
        "medium": lambda: versions(100, 10),
        "large": lambda: versions(400, 20),
    },
    equivalent=lambda expected, result: expected.results == result.results,
    observe=lambda r: {"items_computed": r.computed},
    notes="the store starts empty in each run",
)
