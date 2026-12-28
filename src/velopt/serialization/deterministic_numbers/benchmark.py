"""How many texts do the same values get? Mixed habits against one contract."""

from __future__ import annotations

import random
from collections.abc import Mapping

from velopt.bench import Suite, Variant
from velopt.serialization.deterministic_numbers import baseline, optimized


def _values(distinct: int) -> list[float]:
    """``distinct`` values, each of them met four times in another order."""
    pick = random.Random(distinct)
    pool = [
        round(pick.uniform(-100, 100), pick.randint(0, 6)) for _ in range(distinct - distinct // 4)
    ]
    pool += [pick.gauss(0, 1) * 10.0 ** pick.randint(-20, 20) for _ in range(distinct // 4)]
    return [value for _ in range(4) for value in pick.sample(pool, len(pool))]


def _read_back_the_same(expected: list[str], result: list[str]) -> bool:
    return [float(text) for text in expected] == [float(text) for text in result]


def _observe(texts: list[str]) -> Mapping[str, float]:
    return {
        "distinct_values": len({float(text) for text in texts}),
        "distinct_texts": len(set(texts)),
        "characters": sum(map(len, texts)),
    }


SUITE = Suite(
    technique="serialization.deterministic_numbers",
    variants=(
        Variant("mixed habits", baseline.format_numbers),
        Variant("one contract", optimized.format_numbers),
    ),
    datasets={
        "small": lambda: _values(500),
        "medium": lambda: _values(5_000),
        "large": lambda: _values(50_000),
    },
    equivalent=_read_back_the_same,
    observe=_observe,
    time_is_secondary=True,
    notes="a value with several texts is a cache miss or a false difference",
)
