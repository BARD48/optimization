"""A series of requests that each use one or two entries of a catalogue."""

from __future__ import annotations

import json
import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.caching.progressive_catalogue import Catalogue, Option
from velopt.caching.progressive_catalogue.baseline import WholeCatalogue


@dataclass(frozen=True)
class Work:
    options: list[Option]
    requests: list[tuple[str, list[str]]]  # the text, and the entries its receiver will use


@dataclass(frozen=True)
class Outcome:
    used: list[list[Any]]
    sent_bytes: int
    lookups: int


def _work(size: int, count: int) -> Work:
    pick = random.Random(8)
    pool = sorted({word for word in words(20_000) if len(word) > 3})

    def sentence(length: int) -> str:
        return " ".join(pick.choices(pool, k=length))

    names = [f"{verb}_{noun}" for verb in ("get", "set", "add") for noun in pool]
    options = [
        Option(name, {"about": sentence(20), "arguments": {w: sentence(5) for w in pool[:4]}})
        for name in pick.sample(names, size)
    ]
    requests = []
    for number in range(count):
        used = [option.name for option in pick.sample(options, pick.randint(1, 2))]
        # Nine of ten requests name what they need; the others describe it in different words.
        named = " and ".join(used).replace("_", " ") if number % 10 else "the usual one"
        requests.append((f"Please {named}. {sentence(20)}", used))
    return Work(options, requests)


def _with(make: Callable[[list[Option]], Any]) -> Callable[[Work], Outcome]:
    def run(work: Work) -> Outcome:
        catalogue = make(work.options)
        used, sent, lookups = [], 0, 0
        for request, needed in work.requests:
            payload = catalogue.select(request).payload
            sent += len(payload)
            received = json.loads(payload)
            details = received["details"]
            for name in needed:
                if name not in details:  # the receiver sees the name and asks for the rest
                    if name not in received["names"]:
                        raise LookupError(name)
                    lookups += 1
                    answer = json.dumps(catalogue.lookup(name).option.details).encode()
                    sent += len(answer)
                    details[name] = json.loads(answer)
            used.append([details[name] for name in needed])
        return Outcome(used, sent, lookups)

    return run


SUITE = Suite(
    technique="caching.progressive_catalogue",
    variants=(
        Variant("everything each time", _with(WholeCatalogue)),
        Variant("names, details on demand", _with(Catalogue)),
    ),
    datasets={
        "small": lambda: _work(40, 20),
        "medium": lambda: _work(300, 40),
        "large": lambda: _work(1_000, 40),
    },
    equivalent=lambda expected, result: expected.used == result.used,
    observe=lambda r: {"sent_bytes": r.sent_bytes, "lookups": r.lookups},
    notes="every entry a receiver uses must have the same details in both variants; a lookup is "
    "one more round trip, which costs nothing here",
)
