"""A series of requests from a few sessions, each with its own time, facts and question."""

from __future__ import annotations

import json
import random
from collections.abc import Callable

from velopt.bench import Suite, Variant
from velopt.bench.data import records, text
from velopt.caching.stable_prefix import baseline, optimized
from velopt.caching.stable_prefix.optimized import Part

Requests = list[list[Part]]


def _requests(count: int, rules: int) -> Requests:
    """Two sessions one after the other. Members of the options arrive in changing order."""
    pick = random.Random(5)
    options = [(f"option {row['id']}", row["note"]) for row in records(rules // 20, note_words=10)]
    fixed = text(rules)
    made = []
    for number in range(count):
        pick.shuffle(options)
        made.append(
            [
                Part("time", f"10:{number // 60:02}:{number % 60:02}"),
                Part("options", dict(options), "constant"),
                Part("facts", text(30, seed=number)),
                Part("rules", fixed, "constant"),
                Part("reader", text(40, seed=number * 2 // count), "session"),
                Part("question", text(12, seed=1000 + number)),
            ]
        )
    return made


def _with(prepare: Callable[[list[Part]], bytes]) -> Callable[[Requests], list[bytes]]:
    return lambda requests: [prepare(parts) for parts in requests]


def same_parts(expected: list[bytes], result: list[bytes]) -> bool:
    """Every request holds the same parts with the same content; only their order may differ."""

    def parts(request: bytes) -> dict[str, object]:
        return dict(map(json.loads, request.splitlines()))

    return list(map(parts, expected)) == list(map(parts, result))


def repeated(requests: list[bytes]) -> dict[str, float]:
    """The share of all bytes that a request has in common with the beginning of the one before."""
    same = sum(map(optimized.common_prefix, requests, requests[1:]))
    return {"repeated_share": round(same / sum(map(len, requests)), 3)}


SUITE = Suite(
    technique="caching.stable_prefix",
    variants=(
        Variant("as written", _with(lambda p: baseline.encode_parts(baseline.order_parts(p)))),
        Variant("stable first", _with(lambda p: optimized.encode_parts(optimized.order_parts(p)))),
    ),
    datasets={
        "small": lambda: _requests(20, 400),
        "medium": lambda: _requests(100, 2_000),
        "large": lambda: _requests(200, 10_000),
    },
    equivalent=same_parts,
    observe=repeated,
    time_is_secondary=True,
    notes="repeated_share: bytes equal to the beginning of the request before, of all bytes; what "
    "a service saves for them is its own affair",
)
