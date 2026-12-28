"""Ordering numbered answers: a checked sort, or direct placement."""

from __future__ import annotations

import random
from typing import Any

from velopt.bench import Suite, Variant
from velopt.vectors.index_order import baseline, optimized


def _shuffled(count: int) -> list[dict[str, Any]]:
    items = [{"index": number, "vector": [float(number)]} for number in range(count)]
    random.Random(count).shuffle(items)
    return items


SUITE = Suite(
    technique="vectors.index_order",
    variants=(
        Variant("sort and check", baseline.order_by_index),
        Variant("placed by index", optimized.order_by_index),
    ),
    datasets={
        "small": lambda: _shuffled(5_000),
        "medium": lambda: _shuffled(50_000),
        "large": lambda: _shuffled(300_000),
        "few": lambda: _shuffled(50),
        "in order": lambda: sorted(_shuffled(50_000), key=lambda item: item["index"]),
    },
    notes="'few' has 50 items, as many answers do; 'in order' is sorted already",
)
