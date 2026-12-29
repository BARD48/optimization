"""Blocks against the ladder on a simulated service with known delays that slowly gets slower."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.measurement.probe_ladder import baseline, optimized
from velopt.measurement.probe_ladder.optimized import LadderReport, Rung


@dataclass
class FakeService:
    """Delays in seconds. ``slots``: calls worked on at once, the others queue. Above
    ``streams`` outputs at once share the rate. ``drift``: by this part slower for each second.
    """

    connect: float = 0.040
    request: float = 0.010
    per_input: float = 0.001
    per_output: float = 0.002
    input_size: int = 200
    output_size: int = 50
    slots: int = 100
    streams: int = 100
    drift: float = 0.0

    def __post_init__(self) -> None:
        self._slots = asyncio.Semaphore(self.slots)
        self._active = self.seen = 0

    async def _pass(self, seconds: float) -> None:
        now = asyncio.get_running_loop().time() - 1000.0  # where the virtual clock starts
        await asyncio.sleep(seconds * (1 + self.drift * now))

    async def _work(self, first: Callable[[], None], size_in: int, size_out: int) -> None:
        await self._pass(self.connect)
        await self._pass(self.request)
        async with self._slots:
            await self._pass(self.per_input * size_in)
            first()
            self._active += 1
            try:
                for _ in range(size_out):
                    await self._pass(self.per_output * max(1.0, self._active / self.streams))
            finally:
                self._active -= 1

    async def connect_only(self, first: Callable[[], None]) -> None:
        self.seen += 1
        await self._pass(self.connect)

    async def no_work(self, first: Callable[[], None]) -> None:
        self.seen += 1
        await self._pass(self.connect)
        await self._pass(self.request)

    async def smallest(self, first: Callable[[], None]) -> None:
        self.seen += 1
        await self._work(first, 1, 1)

    async def realistic(self, first: Callable[[], None]) -> None:
        self.seen += 1
        await self._work(first, self.input_size, self.output_size)

    def rungs(self) -> list[Rung]:
        return [
            Rung("connect", self.connect_only),
            Rung("request without work", self.no_work),
            Rung("smallest work", self.smallest),
            Rung("realistic call", self.realistic),
        ]

    def truth(self) -> dict[str, float]:
        """What each step adds while nothing drifts and nothing waits."""
        return {
            "connect": self.connect,
            "request without work": self.request,
            "smallest work": self.per_input,
            "realistic call": self.per_input * (self.input_size - 1),
        }


def climb(
    service: FakeService, *, rounds: int = 20, parallel: tuple[int, ...] = ()
) -> LadderReport:
    async def work() -> LadderReport:
        return await optimized.climb_ladder(
            service.rungs(),
            rounds=rounds,
            parallel=parallel,
            max_calls=10_000,
            clock=asyncio.get_running_loop().time,
            resamples=200,
        )

    return run_virtual(work())


@dataclass(frozen=True)
class Case:
    drift: float
    rounds: int = 20


@dataclass(frozen=True)
class Found:
    steps: tuple[tuple[str, float | None], ...]
    truth: tuple[tuple[str, float], ...]


def _blocks(case: Case) -> Found:
    service = FakeService(drift=case.drift)

    async def work() -> dict[str, float]:
        clock = asyncio.get_running_loop().time
        return await baseline.probe_in_blocks(service.rungs(), rounds=case.rounds, clock=clock)

    return Found(tuple(run_virtual(work()).items()), tuple(service.truth().items()))


def _ladder(case: Case) -> Found:
    service = FakeService(drift=case.drift)
    report = climb(service, rounds=case.rounds)
    steps = {step.name: step.seconds for step in report.steps}
    return Found(tuple((name, steps[name]) for name in service.truth()), _truth(service))


def _truth(service: FakeService) -> tuple[tuple[str, float], ...]:
    return tuple(service.truth().items())


def same_truth(expected: Found, result: Found) -> bool:
    return expected.truth == result.truth


def _facts(found: Found) -> Mapping[str, float]:
    truth = dict(found.truth)
    errors = [abs((value or 0.0) / truth[name] - 1) for name, value in found.steps]
    return {"worst_step_error_pct": round(100 * max(errors), 1)}


SUITE = Suite(
    technique="measurement.probe_ladder",
    variants=(Variant("one rung after the other", _blocks), Variant("interleaved ladder", _ladder)),
    datasets={
        "small": lambda: Case(drift=0.0),  # without drift both are right: the ladder buys nothing
        "medium": lambda: Case(drift=0.002),
        "large": lambda: Case(drift=0.01),
    },
    equivalent=same_truth,
    observe=_facts,
    time_is_secondary=True,
    notes="worst_step_error_pct: the step that is furthest from the delay of the idle service; "
    "under drift the interleaved steps grow too, but all alike",
)
