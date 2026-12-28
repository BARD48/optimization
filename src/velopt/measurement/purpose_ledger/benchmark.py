"""Made-up requests that call a paid service for four reasons, one of them wasteful."""

from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.purpose_ledger.baseline import CallTotals
from velopt.measurement.purpose_ledger.optimized import PurposeLedger

#: purpose -> (calls a request, size of the question, size of the answer)
STEPS = {
    "rewrite": (1, 200, 40),
    "rank": (12, 900, 5),
    "answer": (1, 3_000, 700),
    "title": (1, 2_500, 8),
}


@dataclass(frozen=True)
class Call:
    purpose: str
    sent: int
    received: int


@dataclass(frozen=True)
class Outcome:
    calls: int
    sent: int
    received: int
    explained: int  #: volume with a known purpose
    largest: str


def make_calls(requests: int, seed: int = 1) -> list[Call]:
    pick = random.Random(seed)
    return [
        Call(purpose, int(sent * pick.uniform(0.7, 1.3)), int(received * pick.uniform(0.7, 1.3)))
        for _ in range(requests)
        for purpose, (count, sent, received) in STEPS.items()
        for _ in range(count)
    ]


def _totals(calls: list[Call]) -> Outcome:
    totals = CallTotals()
    for call in calls:
        with totals.call(call.sent) as outputs:
            outputs.append(call.received)
    return Outcome(totals.calls, totals.sent, totals.received, 0, "unknown")


def _ledger(calls: list[Call]) -> Outcome:
    ledger = PurposeLedger()
    for call in calls:
        with ledger.purpose(call.purpose), ledger.call(call.sent) as booked:
            booked.received(call.received)
    total, by_purpose = ledger.total(), ledger.totals()
    explained = sum(entry.sent + entry.received for entry in by_purpose.values())
    return Outcome(total.calls, total.sent, total.received, explained, next(iter(by_purpose)))


def _facts(outcome: Outcome) -> Mapping[str, float]:
    volume = outcome.sent + outcome.received
    return {
        "volume_with_purpose_pct": round(100 * outcome.explained / volume, 1),
        "largest_purpose_named": float(outcome.largest == "rank"),
    }


SUITE = Suite(
    technique="measurement.purpose_ledger",
    variants=(Variant("totals", _totals), Variant("ledger by purpose", _ledger)),
    datasets={
        "small": lambda: make_calls(50),
        "medium": lambda: make_calls(400),
        "large": lambda: make_calls(3_000),
    },
    equivalent=lambda a, b: (a.calls, a.sent, a.received) == (b.calls, b.sent, b.received),
    observe=_facts,
    time_is_secondary=True,
    notes="the calls themselves cost nothing here, so the time is that of the bookkeeping alone",
)
