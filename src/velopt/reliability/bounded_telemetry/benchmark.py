"""How long a caller is held up while the collector needs a few milliseconds for each batch."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.reliability.bounded_telemetry import TelemetryBuffer
from velopt.reliability.bounded_telemetry.baseline import TelemetryList

COLLECTOR_SECONDS = 0.002


@dataclass(frozen=True)
class Load:
    items: list[tuple[int, str]]
    batch: int


@dataclass(frozen=True)
class Outcome:
    delivered: list[tuple[int, str]]
    longest_add: float
    all_adds: float


def _load(items: int, batch: int) -> Load:
    return Load([(number, f"event-{number % 7}") for number in range(items)], batch)


def _run(make: Callable[[Callable[[list[Any]], None], Load], Any]) -> Callable[[Load], Outcome]:
    def run(load: Load) -> Outcome:
        delivered: list[tuple[int, str]] = []

        def collector(items: list[tuple[int, str]]) -> None:
            time.sleep(COLLECTOR_SECONDS)
            delivered.extend(items)

        buffer = make(collector, load)
        clock, longest = time.perf_counter, 0.0
        start = before = clock()
        for item in load.items:
            buffer.add(item)
            now = clock()
            longest, before = max(longest, now - before), now
        buffer_time = clock() - start
        buffer.close()
        return Outcome(delivered, longest, buffer_time)

    return run


def _buffer(send: Callable[[list[Any]], None], load: Load) -> TelemetryBuffer[Any]:
    return TelemetryBuffer(send, capacity=len(load.items), batch=load.batch)


SUITE = Suite(
    technique="reliability.bounded_telemetry",
    variants=(
        Variant(
            "list, caller sends", _run(lambda send, load: TelemetryList(send, batch=load.batch))
        ),
        Variant("bounded buffer", _run(_buffer)),
    ),
    datasets={
        "small": lambda: _load(1_000, 200),
        "medium": lambda: _load(10_000, 500),
        "large": lambda: _load(50_000, 1000),
    },
    equivalent=lambda expected, result: expected.delivered == result.delivered,
    observe=lambda outcome: {
        "longest_add_us": round(outcome.longest_add * 1e6, 1),
        "all_adds_ms": round(outcome.all_adds * 1e3, 3),
    },
    time_is_secondary=True,
    notes="the wall time includes the delivery of everything; the callers feel only the adds",
)
