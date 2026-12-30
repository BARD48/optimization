"""Pages that show the state of the same long job until it is done. Time is simulated."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.shared_poll.baseline import OwnPoller
from velopt.concurrency.shared_poll.optimized import SharedPoller

INTERVAL, POLL_TAKES = 2.0, 0.2


@dataclass(frozen=True)
class Scene:
    #: The second at which each watcher begins to look.
    begins: list[float]
    #: The job makes a step of progress in every second, and is done after so many.
    steps: int


@dataclass(frozen=True)
class Outcome:
    #: What each watcher has seen: always newer states, and the last one at the end.
    seen: list[list[int]]
    polls: int
    #: Longest time between the end of the job and a watcher's seeing it.
    latest: float


def make_scene(watchers: int, seed: int = 1) -> Scene:
    pick = random.Random(seed)
    return Scene([pick.uniform(0, 30) for _ in range(watchers)], 60)


def _through(kind: Callable[..., Any]) -> Callable[[Scene], Outcome]:
    async def work(scene: Scene) -> Outcome:
        loop = asyncio.get_running_loop()
        start, polls = loop.time(), 0

        async def poll() -> int:
            nonlocal polls
            polls += 1
            await asyncio.sleep(POLL_TAKES)
            return min(scene.steps, int(loop.time() - start))

        poller = kind(poll, INTERVAL)

        async def watcher(begins: float) -> tuple[list[int], float]:
            await asyncio.sleep(begins)
            seen: list[int] = []
            async with poller.watch() as states:
                async for state in states:
                    seen.append(state)
                    if state == scene.steps:
                        return seen, loop.time() - start - scene.steps
            return seen, 0.0

        ends = await asyncio.gather(*(watcher(begins) for begins in scene.begins))
        return Outcome([seen for seen, _ in ends], polls, max(late for _, late in ends))

    return lambda scene: run_virtual(work(scene))


def agree(expected: Outcome, result: Outcome) -> bool:
    """Every watcher sees the states in order up to the last one, and not later than allowed."""
    for outcome in (expected, result):
        if any(seen != sorted(seen) for seen in outcome.seen):
            return False
        if outcome.latest > INTERVAL + 2 * POLL_TAKES:
            return False
    return [seen[-1] for seen in expected.seen] == [seen[-1] for seen in result.seen]


SUITE = Suite(
    technique="concurrency.shared_poll",
    variants=(
        Variant("a timer for each watcher", _through(OwnPoller)),
        Variant("one poll for all", _through(SharedPoller)),
    ),
    datasets={
        "small": lambda: make_scene(20),
        "medium": lambda: make_scene(200),
        "large": lambda: make_scene(1_000),
    },
    equivalent=agree,
    observe=lambda outcome: {
        "polls": outcome.polls,
        "seen_late_s": round(outcome.latest, 1),
    },
    time_is_secondary=True,
    notes="every watcher looks at the same job until it is done; a poll takes 0.2 simulated s",
)
