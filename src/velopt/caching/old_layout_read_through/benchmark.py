"""The first requests after a new version with another key format and another entry layout."""

from __future__ import annotations

import hashlib
import json
import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.caching.old_layout_read_through import LayoutMigration
from velopt.caching.old_layout_read_through.baseline import EmptyStart

HASH_ROUNDS = 60  # stands for the cost of computing an entry


@dataclass(frozen=True)
class Upgrade:
    documents: list[str]
    old: dict[str, bytes]
    requests: list[int]


@dataclass(frozen=True)
class Outcome:
    answers: list[tuple[int, str]]
    computed: int


def _facts(document: str) -> tuple[int, str]:
    digest = document.encode()
    for _ in range(HASH_ROUNDS):
        digest = hashlib.sha256(digest + document.encode()).digest()
    return len(document.split()), digest.hex()


def _upgrade(count: int) -> Upgrade:
    pool = words(2_000)
    pick = random.Random(6)
    documents = [" ".join(pick.choices(pool, k=100)) for _ in range(count)]
    old = {}
    for number, document in enumerate(documents):
        length, digest = _facts(document)
        old[f"facts:{number}"] = json.dumps({"words": str(length), "digest": digest}).encode()
    popular = [1 / (rank + 1) for rank in range(count)]
    return Upgrade(documents, old, pick.choices(range(count), popular, k=count * 2))


def _convert(key: tuple[str, int], entry: bytes) -> bytes:
    fields = json.loads(entry)
    return json.dumps([int(fields["words"]), fields["digest"]]).encode()


def _with(make: Callable[[Upgrade], Any]) -> Callable[[Upgrade], Outcome]:
    def run(upgrade: Upgrade) -> Outcome:
        cache = make(upgrade)
        answers, computed = [], 0
        for number in upgrade.requests:
            entry = cache.get(("facts", number))
            if entry is None:
                computed += 1
                entry = json.dumps(_facts(upgrade.documents[number])).encode()
                cache.set(("facts", number), entry)
            length, digest = json.loads(entry)
            answers.append((length, digest))
        return Outcome(answers, computed)

    return run


def _budget(upgrade: Upgrade) -> int:
    return sum(map(len, upgrade.old.values())) * 9 // 10


def _reading_through(upgrade: Upgrade) -> LayoutMigration[tuple[str, int], str, bytes]:
    return LayoutMigration(
        {},
        dict(upgrade.old),
        old_key=lambda key: f"{key[0]}:{key[1]}",
        convert=_convert,
        budget=_budget(upgrade),
    )


SUITE = Suite(
    technique="caching.old_layout_read_through",
    variants=(
        Variant("empty start", _with(lambda upgrade: EmptyStart(_budget(upgrade)))),
        Variant("read through", _with(_reading_through)),
    ),
    datasets={
        "small": lambda: _upgrade(50),
        "medium": lambda: _upgrade(400),
        "large": lambda: _upgrade(1_500),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda r: {"computed": r.computed},
    notes="the budget holds nine tenths of the old entries; computing an entry is some hashing "
    "here, so the gain in time depends on what a real entry costs",
)
