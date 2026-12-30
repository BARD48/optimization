"""Ten hits for a reader of most spaces: by a list of keys and by the condition."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database.condition_not_keys import baseline, optimized
from velopt.database.condition_not_keys.example import documents

SPACES = 8
SCOPES = frozenset(f"space-{n}" for n in range(6))
EXCLUDED = frozenset(range(0, 200, 7))


@dataclass(frozen=True)
class Found:
    rows: list[tuple[Any, ...]]
    values_moved: int


def _by_keys(connection: Any) -> Found:
    result = baseline.search(connection, SCOPES, EXCLUDED, limit=10, cap=10**9)
    return Found(list(result.rows), result.keys_moved)


def _by_condition(connection: Any) -> Found:
    condition = optimized.AccessCondition(SCOPES, EXCLUDED)
    rows = condition.select(connection, "doc", ["id", "rank"], order_by="rank", limit=10)
    return Found(rows, len(SCOPES) + len(EXCLUDED))


SUITE = Suite(
    technique="database.condition_not_keys",
    variants=(Variant("expanded keys", _by_keys), Variant("condition", _by_condition)),
    datasets={
        "small": lambda: documents(4_000, SPACES),
        "medium": lambda: documents(40_000, SPACES),
        "large": lambda: documents(100_000, SPACES),
    },
    equivalent=lambda a, b: a.rows == b.rows,
    observe=lambda found: {"values_moved": found.values_moved},
    notes="values_moved: keys, or scopes and excluded keys, handed from the rights to the search",
)
