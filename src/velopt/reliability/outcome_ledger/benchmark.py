"""Requests of which some fail, are cancelled or run out of time, and a process that dies."""

from __future__ import annotations

import asyncio
import random
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.reliability.outcome_ledger import baseline, optimized

ENDS: dict[str, type[BaseException] | None] = {
    "done": None,
    "failed": ValueError,
    "cancelled": asyncio.CancelledError,
    "timed out": TimeoutError,
}


@dataclass(frozen=True)
class Request:
    name: str
    costs: tuple[int, ...]
    end: str


@dataclass(frozen=True)
class Outcome:
    requests: list[Request]
    finished: int
    finished_cost: float
    booked: int
    booked_cost: float


def _requests(count: int) -> list[Request]:
    pick = random.Random(count)
    ends = pick.choices(list(ENDS), [80, 5, 10, 5], k=count - 4) + ["process died"] * 4
    return [
        Request(f"request {n}", tuple(pick.randint(1, 9) for _ in range(pick.randint(1, 5))), end)
        for n, end in enumerate(ends)
    ]


def _in_a_folder(
    run: Callable[[list[Request], Path], Outcome],
) -> Callable[[list[Request]], Outcome]:
    def wrapped(requests: list[Request]) -> Outcome:
        with tempfile.TemporaryDirectory(prefix="velopt-") as folder:
            return run(requests, Path(folder, "books.sqlite"))

    return wrapped


def _at_the_end(requests: list[Request], path: Path) -> Outcome:
    log = baseline.FinishedLog(path)
    for request in requests:
        cost = 0
        for each in request.costs:
            cost += each
        if request.end == "done":
            log.finished(request.name, 0.0, cost)
    entries, total = log.totals()
    log.close()
    return Outcome(requests, entries, total, entries, total)


def _from_the_start(requests: list[Request], path: Path) -> Outcome:
    ledger = optimized.OutcomeLedger(path, instance="worker")
    for request in requests:
        entry = ledger.open(request.name)
        try:
            for cost in request.costs:
                entry.add_cost(cost)
            if request.end != "process died":
                with entry:
                    if error := ENDS[request.end]:
                        raise error()
        except (ValueError, TimeoutError, asyncio.CancelledError):
            continue
    ledger.close()
    ledger = optimized.OutcomeLedger(path, instance="worker")
    totals = ledger.totals()
    ledger.close()
    done = totals["done"]
    return Outcome(
        requests,
        done.entries,
        done.cost,
        sum(total.entries for total in totals.values()),
        sum(total.cost for total in totals.values()),
    )


SUITE = Suite(
    technique="reliability.outcome_ledger",
    variants=(
        Variant("written at the end", _in_a_folder(_at_the_end)),
        Variant("open and close", _in_a_folder(_from_the_start)),
    ),
    datasets={
        "small": lambda: _requests(100),
        "medium": lambda: _requests(1_000),
        "large": lambda: _requests(5_000),
    },
    equivalent=lambda expected, result: (
        (expected.finished, expected.finished_cost) == (result.finished, result.finished_cost)
    ),
    observe=lambda outcome: {
        "requests": len(outcome.requests),
        "in_the_books": outcome.booked,
        "cost": sum(sum(request.costs) for request in outcome.requests),
        "cost_in_the_books": outcome.booked_cost,
    },
    time_is_secondary=True,
    notes="both must agree on the finished requests; the requests themselves take no time here",
)
