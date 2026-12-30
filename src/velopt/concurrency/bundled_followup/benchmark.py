"""A caller that edits files one by one and asks for two checks after each edit."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from functools import partial
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.bundled_followup import baseline, optimized

TRIP_SECONDS = 0.05


@dataclass(frozen=True)
class Outcome:
    findings: list[dict[str, list[str]]]
    trips: int
    seconds: float


async def _long_lines(texts: Sequence[str]) -> list[str]:
    return [f"long line in {t[:8]}" for t in texts if len(t) > 60]


async def _tabs(texts: Sequence[str]) -> list[str]:
    return [f"tab in {t[:8]}" for t in texts if "\t" in t]


CHECKS = {"long lines": _long_lines, "tabs": _tabs}


def _edits(number: int) -> list[str]:
    return [f"edit{n:04d} " + "x" * (n % 90) + ("\t" if n % 7 == 0 else "") for n in range(number)]


def _run(bundled: bool) -> Callable[[list[str]], Outcome]:
    def run(edits: list[str]) -> Outcome:
        async def main() -> Outcome:
            loop = asyncio.get_running_loop()
            trips = 0

            async def send(there: Callable[[], Awaitable[Any]]) -> Any:
                nonlocal trips
                trips += 1
                await asyncio.sleep(TRIP_SECONDS)
                return await there()

            found = []
            start = loop.time()
            for text in edits:

                async def step(text: str = text) -> str:
                    return text

                changed = lambda result: [result]  # noqa: E731
                if bundled:
                    answer = await send(
                        partial(optimized.with_checks, step, CHECKS, changed=changed)
                    )
                else:
                    answer = await baseline.step_then_checks(send, step, CHECKS, changed=changed)
                found.append({k: list(v) for k, v in answer.findings.items()})
            return Outcome(found, trips, loop.time() - start)

        return run_virtual(main())

    return run


SUITE = Suite(
    technique="concurrency.bundled_followup",
    variants=(
        Variant("step, then checks", _run(False)),
        Variant("checks bundled", _run(True)),
    ),
    datasets={
        "small": lambda: _edits(30),
        "medium": lambda: _edits(200),
        "large": lambda: _edits(1000),
    },
    equivalent=lambda expected, result: expected.findings == result.findings,
    observe=lambda outcome: {"round_trips": outcome.trips, "virtual_s": outcome.seconds},
    time_is_secondary=True,
    notes="a round trip is simulated; the checks themselves cost the same either way",
)
