"""Wait until a system is really idle before the next arm of a comparison begins.

A request returns, and what it set off goes on: a job in a queue, a delayed write, a cleanup. If
the next arm starts at once, that work is counted there, and the arm that caused it looks cheap.
A fixed pause is too short on the bad day and wasted on all others. Here every queue and task list
is asked, again and again, and the wait ends when all of them have been empty several times in a
row. If they do not become empty in time, the error names what is still busy.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable, Iterator, Mapping

#: Returns how much is waiting or in progress; 0 is idle.
Probe = Callable[[], float]


class StillBusy(TimeoutError):
    """The system did not become idle in time.

    ``busy`` maps the name of each probe that was not at zero to its last value, or to ``None`` if
    it could not be read.
    """

    def __init__(self, busy: Mapping[str, float | None], waited: float) -> None:
        self.busy = dict(busy)
        shown = ", ".join(
            f"{name} ({'unreadable' if value is None else f'{value:g}'})"
            for name, value in self.busy.items()
        )
        super().__init__(f"after {waited:.1f} s still busy: {shown or 'not idle long enough'}")


def _look(probes: Mapping[str, Probe]) -> dict[str, float | None]:
    """The probes that are not at zero. One that fails counts as busy, because nobody knows."""
    busy: dict[str, float | None] = {}
    for name, probe in probes.items():
        try:
            value = probe()
        except Exception:
            busy[name] = None
            continue
        if value != 0:
            busy[name] = value
    return busy


def _wait(
    probes: Mapping[str, Probe],
    checks: int,
    interval: float,
    timeout: float,
    clock: Callable[[], float],
) -> Iterator[float]:
    """Yield the pauses to make; the end of the iteration means idle."""
    if not probes:
        raise ValueError("without probes nothing can be said about being idle")
    if checks < 1 or not interval >= 0 or not timeout > 0:
        raise ValueError("checks must be at least 1, interval not negative, timeout above 0")
    start, idle_checks = clock(), 0
    while True:
        busy = _look(probes)
        idle_checks = 0 if busy else idle_checks + 1
        if idle_checks == checks:
            return
        waited = clock() - start
        if waited >= timeout:
            raise StillBusy(busy, waited)
        yield interval


def wait_until_idle(
    probes: Mapping[str, Probe],
    *,
    checks: int = 3,
    interval: float = 0.05,
    timeout: float = 30.0,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], object] = time.sleep,
) -> float:
    """Return when all ``probes`` were at zero ``checks`` times in a row; the seconds it took.

    Call it before the first arm and after every arm. Checking more than once catches work that is
    between two queues at the moment of a look. Raises :class:`StillBusy` after ``timeout``
    seconds. In a running event loop use :func:`wait_until_idle_async`, or its tasks cannot end.
    """
    start = clock()
    for pause in _wait(probes, checks, interval, timeout, clock):
        sleep(pause)
    return clock() - start


async def wait_until_idle_async(
    probes: Mapping[str, Probe],
    *,
    checks: int = 3,
    interval: float = 0.05,
    timeout: float = 30.0,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
) -> float:
    """:func:`wait_until_idle` for a running event loop. May be cancelled at any time."""
    start = clock()
    for pause in _wait(probes, checks, interval, timeout, clock):
        await sleep(pause)
    return clock() - start
