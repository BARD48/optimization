"""Notes of very different length for messages of 6,000 characters."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.serialization.whole_items.baseline import join_and_cut
from velopt.serialization.whole_items.optimized import Packed, PackItem, pack_whole

BUDGET = 6_000


@dataclass(frozen=True)
class Outcome:
    messages: list[list[PackItem]]
    packed: list[Packed]


def make_messages(count: int, seed: int = 1) -> list[list[PackItem]]:
    """Some fit as they are, most do not; one item in fifty is larger than a whole message."""
    pick, pool = random.Random(seed), words(4_000, seed)

    def text() -> str:
        length = 1_500 if pick.random() < 0.02 else int(10 * 2 ** pick.uniform(0, 4))
        start = pick.randrange(len(pool) - length)
        return " ".join(pool[start : start + length])

    return [
        [
            PackItem(f"note-{number}", text(), priority=pick.randint(0, 4))
            for number in range(pick.randint(1, 30))
        ]
        for _ in range(count)
    ]


def _through(pack: Callable[..., Packed]) -> Callable[[list[list[PackItem]]], Outcome]:
    return lambda messages: Outcome(messages, [pack(items, BUDGET) for items in messages])


def sound(expected: Outcome, result: Outcome) -> bool:
    """Same text where everything fits; elsewhere within the limit and nothing false."""
    for items, first, second in zip(expected.messages, expected.packed, result.packed, strict=True):
        texts = {item.name: item.text for item in items}
        if len(first.whole) == len(items) and first != second:
            return False
        for packed in (first, second):
            if len(packed.text) > BUDGET or any(texts[n] not in packed.text for n in packed.whole):
                return False
            names = (*packed.whole, *packed.cut, *packed.pointed, *packed.unnamed)
            if sorted(names) != sorted(texts):
                return False
    return True


def _facts(outcome: Outcome) -> dict[str, float]:
    urgent = [{i.name for i in items if i.priority == 4} for items in outcome.messages]
    served = sum(len(u & {*p.whole}) for u, p in zip(urgent, outcome.packed, strict=True))
    return {
        "broken": sum(len(packed.cut) for packed in outcome.packed),
        "not_mentioned": sum(len(packed.unnamed) for packed in outcome.packed),
        "urgent_whole_pct": round(100 * served / max(1, sum(map(len, urgent)))),
    }


SUITE = Suite(
    technique="serialization.whole_items",
    variants=(
        Variant("join, then cut", _through(join_and_cut)),
        Variant("whole items by priority", _through(pack_whole)),
    ),
    datasets={
        "small": lambda: make_messages(100),
        "medium": lambda: make_messages(1_000),
        "large": lambda: make_messages(5_000),
    },
    equivalent=sound,
    observe=_facts,
    time_is_secondary=True,
    notes="urgent_whole_pct: how many items of the highest priority are in the message as a whole",
)
