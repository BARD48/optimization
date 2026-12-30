"""Answers of a search service, some empty, some cut off: what does the caller get to know?"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import records
from velopt.reliability.unusable_is_not_empty.baseline import items_or_nothing
from velopt.reliability.unusable_is_not_empty.optimized import Unusable, interpret, resolve


def parse(raw: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = json.loads(raw)["results"]
    return found


def answers(count: int) -> list[str]:
    pick, rows = random.Random(count), records(200)
    made = []
    for _ in range(count):
        kind = pick.choices(["full", "empty", "cut", "wrong shape"], [80, 10, 6, 4])[0]
        found = pick.sample(rows, 10) if kind in ("full", "cut") else []
        text = json.dumps({"results": found})
        made.append({"cut": text[:-30], "wrong shape": '{"error": "busy"}'}.get(kind, text))
    return made


@dataclass(frozen=True)
class Handled:
    items: list[list[dict[str, Any]]]
    known_unusable: int


def _lists(raws: list[str]) -> Handled:
    return Handled([items_or_nothing(raw, parse) for raw in raws], 0)


def _outcomes(raws: list[str]) -> Handled:
    outcomes = [interpret(raw, parse) for raw in raws]
    items = [resolve(o, ok=list, empty=list, unusable=lambda reason: []) for o in outcomes]
    return Handled(items, sum(isinstance(outcome, Unusable) for outcome in outcomes))


SUITE = Suite(
    technique="reliability.unusable_is_not_empty",
    variants=(Variant("empty list", _lists), Variant("explicit outcome", _outcomes)),
    datasets={
        "small": lambda: answers(200),
        "medium": lambda: answers(1_000),
        "large": lambda: answers(5_000),
    },
    equivalent=lambda a, b: a.items == b.items,
    observe=lambda handled: {
        "looked_empty": sum(not items for items in handled.items),
        "known_unusable": handled.known_unusable,
    },
    time_is_secondary=True,
    notes="both give the same items; only one can tell the unusable answers from the empty ones",
)
