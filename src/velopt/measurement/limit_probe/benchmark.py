"""A guess against the probe, on simulated services whose limits are known, in simulated time."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.measurement.limit_probe import baseline, optimized
from velopt.measurement.limit_probe.optimized import LimitReport, Reply

TARGET = "http://127.0.0.1:8080/work"


@dataclass
class FakeService:
    """Refuses above ``parallel`` calls at once, or above ``per_window`` in ``window`` seconds.

    ``fixed`` windows start at multiples of ``window``; otherwise the window slides. ``states`` is
    what a refusal says about the wait, as a factor of the true one.
    """

    parallel: int | None = None
    per_window: int | None = None
    window: float = 60.0
    fixed: bool = False
    per_key: bool = False
    states: float | None = 1.0
    latency: float = 0.25
    seen: int = 0
    running: dict[str, int] = field(default_factory=dict)
    most: int = 0
    passed: dict[str, deque[float]] = field(default_factory=dict)

    async def __call__(self, target: str, key: str) -> Reply:
        self.seen += 1
        now = asyncio.get_running_loop().time()
        owner = key if self.per_key else ""
        times = self.passed.setdefault(owner, deque())
        start = now // self.window * self.window if self.fixed else now - self.window
        while times and (times[0] < start if self.fixed else times[0] <= start):
            times.popleft()
        if self.per_window is not None and len(times) >= self.per_window:
            wait = (start if self.fixed else times[0]) + self.window - now
            return Reply(False, None if self.states is None else wait * self.states)
        if self.parallel is not None and self.running.get(owner, 0) >= self.parallel:
            return Reply(False)
        times.append(now)
        self.running[owner] = self.running.get(owner, 0) + 1
        self.most = max(self.most, sum(self.running.values()))
        try:
            await asyncio.sleep(self.latency)
        finally:
            self.running[owner] -= 1
        return Reply(True)


def probe(service: FakeService, **options: Any) -> LimitReport:
    """Run the probe against a simulated service, in simulated time."""

    async def work() -> LimitReport:
        clock = asyncio.get_running_loop().time
        return await optimized.probe_limits(service, TARGET, clock=clock, **options)

    return run_virtual(work())


@dataclass(frozen=True)
class Limits:
    parallel: int | None = None
    per_window: int | None = None

    def service(self) -> FakeService:
        return FakeService(self.parallel, self.per_window)


@dataclass(frozen=True)
class Findings:
    found: tuple[tuple[str, int | None], ...]
    truth: tuple[Limits, ...]
    calls: int


def _guess(services: Sequence[Limits]) -> Findings:
    found, calls = [], 0
    for limits in services:
        service = limits.service()
        limit = run_virtual(baseline.guess_limit(service, TARGET))
        found.append(("none" if limit is None else "parallel", limit))
        calls += service.seen
    return Findings(tuple(found), tuple(services), calls)


def _probe(services: Sequence[Limits]) -> Findings:
    found, calls = [], 0
    for limits in services:
        service = limits.service()
        report = probe(service)
        found.append((report.kind, report.limit))
        calls += service.seen
    return Findings(tuple(found), tuple(services), calls)


def _right(answer: tuple[str, int | None], limits: Limits) -> bool:
    if limits.parallel is not None:
        return answer == ("parallel", limits.parallel)
    return answer == (("none" if limits.per_window is None else "window"), limits.per_window)


def right_when_simple(expected: Findings, result: Findings) -> bool:
    """Without a limit per window, both must be right."""
    return expected.truth == result.truth and all(
        _right(first, limits) and _right(second, limits)
        for first, second, limits in zip(expected.found, result.found, expected.truth, strict=True)
        if limits.per_window is None
    )


def _facts(findings: Findings) -> Mapping[str, float]:
    pairs = zip(findings.found, findings.truth, strict=True)
    return {
        "wrong": sum(not _right(answer, limits) for answer, limits in pairs),
        "of": len(findings.truth),
        "calls": findings.calls,
    }


SERVICES = (
    Limits(),
    Limits(parallel=3),
    Limits(parallel=4, per_window=200),
    Limits(per_window=10),
    Limits(per_window=100),
)

SUITE = Suite(
    technique="measurement.limit_probe",
    variants=(Variant("guess", _guess), Variant("stepped probe", _probe)),
    datasets={
        "small": lambda: SERVICES,
        "medium": lambda: SERVICES * 4,
        "large": lambda: SERVICES * 16,
    },
    equivalent=right_when_simple,
    observe=_facts,
    time_is_secondary=True,
    notes="wrong: services whose kind of limit or its size was not recognised; time is simulated, "
    "a real probe is slow because of its pauses",
)
