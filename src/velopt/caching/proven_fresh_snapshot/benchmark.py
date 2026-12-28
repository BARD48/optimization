"""Requests that need the current settings, which change now and then."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.caching.proven_fresh_snapshot import ProvenSnapshot
from velopt.caching.proven_fresh_snapshot.baseline import ReadEachTime

REQUESTS_A_SECOND = 20
SECONDS_BETWEEN_CHANGES = 25


@dataclass(frozen=True)
class Outcome:
    answers: list[dict[str, int]]
    reads: int
    markers: int


class Source:
    """A store behind three round trips, with a channel that delivers at once."""

    def __init__(self) -> None:
        self.now, self.version, self.reads, self.markers = 0.0, 1, 0, 0
        self.snapshot: ProvenSnapshot[dict[str, int]] | None = None

    async def read(self) -> tuple[int, dict[str, int]]:
        self.reads += 1
        version = self.version
        for _ in range(3):
            await asyncio.sleep(0)
        return version, {"limit": version * 10}

    def change(self) -> None:
        self.version += 1
        if self.snapshot:
            self.snapshot.changed(self.version)

    async def send_marker(self, marker: int) -> None:
        self.markers += 1
        if self.snapshot:
            self.snapshot.marker_returned(marker)


def _with(make: Callable[[Source], Any]) -> Callable[[int], Outcome]:
    async def serve(seconds: int) -> Outcome:
        source = Source()
        value = make(source)
        answers = []
        for second in range(1, seconds + 1):
            source.now = float(second)
            if source.snapshot:
                await source.snapshot.beat()
            if second % SECONDS_BETWEEN_CHANGES == 0:
                source.change()
            for _ in range(REQUESTS_A_SECOND):
                answers.append(await value.get())
        if source.snapshot:
            await source.snapshot.aclose()
        return Outcome(answers, source.reads, source.markers)

    return lambda seconds: asyncio.run(serve(seconds))


def _proven(source: Source) -> ProvenSnapshot[dict[str, int]]:
    source.snapshot = ProvenSnapshot(
        source.read, source.send_marker, max_age=3, clock=lambda: source.now
    )
    source.snapshot.channel_up()
    return source.snapshot


SUITE = Suite(
    technique="caching.proven_fresh_snapshot",
    variants=(
        Variant("read each time", _with(lambda source: ReadEachTime(source.read))),
        Variant("proven snapshot", _with(_proven)),
    ),
    datasets={"small": lambda: 30, "medium": lambda: 150, "large": lambda: 600},
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda r: {"reads": r.reads, "markers": r.markers},
    notes=f"{REQUESTS_A_SECOND} requests a second, one marker a second; a read is a few turns of "
    "the event loop here, a real one also crosses a network",
)
