"""A new function with a rare mistake: switched on, or tried in the shadow of the old one."""

from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from velopt.bench import Suite, Variant
from velopt.measurement.shadow_compare import baseline, optimized
from velopt.measurement.shadow_compare.example import faster_total, total


@dataclass(frozen=True)
class Bill:
    prices: list[str]
    whole_cents: bool


def make_bills(count: int) -> list[Bill]:
    """One in fifty has a price with half a cent, where binary fractions round differently."""
    rng = random.Random(count)
    bills = []
    for _ in range(count):
        prices = [f"{rng.randrange(1, 10_000) / 100:.2f}" for _ in range(20)]
        half = rng.random() < 0.02
        if half:
            prices[0] += "5"
        bills.append(Bill(prices, not half))
    return bills


@dataclass(frozen=True)
class Outcome:
    ordinary: tuple[str, ...]
    wrong_returned: int
    mistakes_found: int


def _outcome(bills: list[Bill], returned: list[str], found: int) -> Outcome:
    pairs = list(zip(bills, returned, strict=True))
    return Outcome(
        ordinary=tuple(answer for bill, answer in pairs if bill.whole_cents),
        wrong_returned=sum(answer != total(bill.prices) for bill, answer in pairs),
        mistakes_found=found,
    )


def _switch(bills: list[Bill]) -> Outcome:
    add_up = baseline.switched(total, faster_total, use_new=True)
    return _outcome(bills, [add_up(bill.prices) for bill in bills], found=0)


def _shadow(bills: list[Bill]) -> Outcome:
    with optimized.ShadowRunner(
        total,
        faster_total,
        until=datetime.now(UTC) + timedelta(hours=1),
        sample=0.25,
        max_pending=len(bills),
        seed=1,
    ) as add_up:
        returned = [add_up(bill.prices) for bill in bills]
    return _outcome(bills, returned, add_up.counts.different)


def same_for_ordinary_bills(expected: Outcome, result: Outcome) -> bool:
    """The new function is right for whole cents. The others are the mistake to be found."""
    return expected.ordinary == result.ordinary


def _facts(outcome: Outcome) -> Mapping[str, float]:
    return {
        "wrong_returned": outcome.wrong_returned,
        "mistakes_found": outcome.mistakes_found,
    }


SUITE = Suite(
    technique="measurement.shadow_compare",
    variants=(Variant("switch to the new one", _switch), Variant("a quarter in shadow", _shadow)),
    datasets={
        "small": lambda: make_bills(500),
        "medium": lambda: make_bills(2_000),
        "large": lambda: make_bills(8_000),
    },
    equivalent=same_for_ordinary_bills,
    observe=_facts,
    time_is_secondary=True,
    notes="wrong_returned: wrong totals that callers got; mistakes_found: differences reported",
)
