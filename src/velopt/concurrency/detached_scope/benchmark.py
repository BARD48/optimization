"""Requests with a deadline and a budget in their context, each of which starts longer work."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass, field

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.detached_scope import baseline, optimized


@dataclass
class Account:
    """What a request may use, and what is booked on it by whoever sees it in the context."""

    ends: float
    seconds: float = 0.0


@dataclass
class Outcome:
    answers: list[int]
    work_done: int = 0
    booked_on_requests: float = 0.0
    accounts: list[Account] = field(default_factory=list)


account: ContextVar[Account | None] = ContextVar("account", default=None)


async def _step(seconds: float) -> None:
    """A call somewhere deep inside that respects the deadline and books its time."""
    mine = account.get()
    if mine is not None and asyncio.get_running_loop().time() >= mine.ends:
        raise TimeoutError("the deadline of the request has passed")
    await asyncio.sleep(seconds)
    if mine is not None:
        mine.seconds += seconds


def _service(detached: bool) -> Callable[[int], Outcome]:
    async def serve(requests: int) -> Outcome:
        loop, outcome = asyncio.get_running_loop(), Outcome([])
        tasks: set[asyncio.Task[None]] = set()
        owner = optimized.DetachedOwner("index", limit=requests, on_error=lambda *_: None)

        async def index() -> None:
            for _ in range(6):
                await _step(0.3)
            outcome.work_done += 1

        async def request(number: int) -> int:
            mine = Account(ends=loop.time() + 1)
            account.set(mine)
            outcome.accounts.append(mine)
            await _step(0.2)
            if detached:
                optimized.run_detached(index, owner=owner)
            else:
                baseline.run_in_background(index(), tasks)
            return number * number

        outcome.answers = await asyncio.gather(*(request(number) for number in range(requests)))
        if detached:
            await owner.aclose(finish=60)
        else:
            await asyncio.gather(*tasks, return_exceptions=True)
        outcome.booked_on_requests = sum(mine.seconds for mine in outcome.accounts)
        return outcome

    return lambda requests: run_virtual(serve(requests))


SUITE = Suite(
    technique="concurrency.detached_scope",
    variants=(
        Variant("inherits the request's context", _service(False)),
        Variant("detached, with an owner", _service(True)),
    ),
    datasets={"small": lambda: 50, "medium": lambda: 500, "large": lambda: 3000},
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {
        "background_work_done": outcome.work_done,
        "seconds_booked_per_request": round(outcome.booked_on_requests / len(outcome.answers), 2),
    },
    time_is_secondary=True,
    notes="simulated; a request takes 0.2 s of its deadline of 1 s, the work it starts 1.8 s",
)
