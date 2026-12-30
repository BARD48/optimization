"""Send requests when they are due, not when the last answer has come.

A script that sends the next request after the answer is polite: while the server stands still, it
sends nothing, and a stall of a minute appears as one slow request. Real users keep coming. Here
requests start on a fixed schedule, and latency counts from the moment a request was *due*, so
everyone who had to wait during the stall is in the figures.
"""

from __future__ import annotations

import asyncio
import math
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

#: Sends request number n and returns when its answer is complete. An exception is a failure.
Send = Callable[[int], Awaitable[object]]


@dataclass
class LoadResult:
    """``latencies`` holds the seconds of every request that succeeded, in order of completion.

    ``errors`` counts failures by exception type; they have no latency, because an error that comes
    fast would make the server look good. ``latest_start`` is how late the load generator itself
    started a request at worst: if that is large, the figures say more about the generator.
    """

    latencies: list[float] = field(default_factory=list)
    errors: dict[str, int] = field(default_factory=dict)
    seconds: float = 0.0
    most_in_flight: int = 0
    latest_start: float = 0.0

    def quantile(self, share: float) -> float | None:
        """The latency that ``share`` of the successful requests did not exceed."""
        if not 0 <= share <= 1:
            raise ValueError("share must be between 0 and 1")
        if not self.latencies:
            return None
        ordered = sorted(self.latencies)
        return ordered[max(1, math.ceil(share * len(ordered) - 1e-9)) - 1]


class _Recorder:
    def __init__(self, send: Send, clock: Callable[[], float]) -> None:
        self.send, self.clock, self.result = send, clock, LoadResult()
        self.began = clock()
        self.in_flight = 0

    async def one(self, number: int, due: float) -> None:
        result = self.result
        result.latest_start = max(result.latest_start, self.clock() - due)
        self.in_flight += 1
        result.most_in_flight = max(result.most_in_flight, self.in_flight)
        try:
            await self.send(number)
        except Exception as error:
            kind = type(error).__name__
            result.errors[kind] = result.errors.get(kind, 0) + 1
        else:
            result.latencies.append(self.clock() - due)
        finally:
            self.in_flight -= 1

    def finish(self) -> LoadResult:
        self.result.seconds = self.clock() - self.began
        return self.result


async def run_open_loop(
    send: Send,
    *,
    rate: float,
    requests: int,
    max_in_flight: int = 1000,
    clock: Callable[[], float] = time.perf_counter,
) -> LoadResult:
    """Start ``requests`` requests, ``rate`` per second, whether or not earlier ones are answered.

    At most ``max_in_flight`` are open at once, to protect this process. A request that has to wait
    for that is late, and its latency still counts from the time it was due. Cancelling this
    coroutine cancels all open requests.
    """
    if rate <= 0 or requests < 1 or max_in_flight < 1:
        raise ValueError("rate must be positive, requests and max_in_flight at least 1")
    recorder = _Recorder(send, clock)
    places = asyncio.Semaphore(max_in_flight)

    async def request(number: int, due: float) -> None:
        try:
            await recorder.one(number, due)
        finally:
            places.release()

    async with asyncio.TaskGroup() as tasks:
        for number in range(requests):
            due = recorder.began + number / rate
            await asyncio.sleep(0)  # also when requests are late: let the open ones move
            while (early := due - clock()) > 0:  # some systems end a sleep before its time
                await asyncio.sleep(early)
            await places.acquire()
            tasks.create_task(request(number, due))
    return recorder.finish()


async def run_closed_loop(
    send: Send,
    *,
    callers: int,
    requests: int,
    clock: Callable[[], float] = time.perf_counter,
) -> LoadResult:
    """``callers`` that each send the next request as soon as the last one is answered.

    The right model for batch jobs and for finding the highest throughput. For users who come by
    themselves it hides waiting: use :func:`run_open_loop`.
    """
    if callers < 1 or requests < 1:
        raise ValueError("callers and requests must be at least 1")
    recorder = _Recorder(send, clock)
    numbers = iter(range(requests))

    async def caller() -> None:
        for number in numbers:
            await recorder.one(number, clock())

    async with asyncio.TaskGroup() as tasks:
        for _ in range(callers):
            tasks.create_task(caller())
    return recorder.finish()
