"""Three probers ask a service that uses two of its three dependencies all the time."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.reliability.readiness_evidence import Readiness
from velopt.reliability.readiness_evidence.baseline import ready

PROBERS = 3
SECONDS_BETWEEN_ROUNDS = 5.0


@dataclass(frozen=True)
class Outcome:
    answers: list[bool]
    checks: int


class _Service:
    """``database`` and ``cache`` carry traffic; nothing but checks ever touches ``search``."""

    def __init__(self) -> None:
        self.now = 0.0
        self.checks = 0
        self.search_is_down = False

    def check(self, name: str) -> Callable[[], Awaitable[None]]:
        async def check() -> None:
            self.checks += 1
            for _ in range(3):  # the round trips of a small query
                await asyncio.sleep(0)
            if name == "search" and self.search_is_down:
                raise ConnectionError(name)

        return check


def _run(make: Callable[[_Service, dict[str, Any]], Any]) -> Callable[[int], Outcome]:
    async def rounds(count: int) -> Outcome:
        service = _Service()
        checks = {name: service.check(name) for name in ("database", "cache", "search")}
        probe, traffic = make(service, checks)
        answers: list[bool] = []
        for number in range(count):
            service.now += SECONDS_BETWEEN_ROUNDS
            service.search_is_down = number % 10 in (4, 5)
            traffic()
            answers += await asyncio.gather(*(probe() for _ in range(PROBERS)))
        return Outcome(answers, service.checks)

    return lambda count: asyncio.run(rounds(count))


def _ask_everything(service: _Service, checks: dict[str, Any]) -> Any:
    return (lambda: ready(checks.values())), (lambda: None)


def _evidence(service: _Service, checks: dict[str, Any]) -> Any:
    readiness = Readiness(checks, max_age=4, clock=lambda: service.now)

    async def probe() -> bool:
        return (await readiness.report()).ready

    def traffic() -> None:
        readiness.saw("database")
        readiness.saw("cache")

    return probe, traffic


SUITE = Suite(
    technique="reliability.readiness_evidence",
    variants=(
        Variant("ask everything", _run(_ask_everything)),
        Variant("evidence", _run(_evidence)),
    ),
    datasets={"small": lambda: 50, "medium": lambda: 500, "large": lambda: 1_000},
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {"probes": len(outcome.answers), "checks": outcome.checks},
    time_is_secondary=True,
    notes="the checks cost nothing here; in a real service each one is a round trip",
)
