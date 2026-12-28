"""Readiness that rests on evidence.

If a request has just used the database, the database works; asking again proves nothing new. Only
when there is no recent evidence does one short check run, shared by everybody who asks meanwhile.
The answer tells apart what calls for different reactions: a dependency that cannot be reached, one
that is slow, and one that works but has no free capacity for a check.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass


class Saturated(Exception):
    """A check raises this when all capacity is in use: busy is not down."""


@dataclass(frozen=True)
class DependencyState:
    """``state``: ``up``, ``busy``, ``slow`` or ``unreachable``.

    ``age`` is the number of seconds since the last success (``None``: never), and ``stale`` says
    that this is too long ago to be evidence, so that the state rests on the last check alone.
    """

    state: str
    age: float | None
    stale: bool
    detail: str = ""


@dataclass(frozen=True)
class ReadinessReport:
    ready: bool
    dependencies: Mapping[str, DependencyState]


@dataclass
class _Dependency:
    check: Callable[[], Awaitable[object]]
    succeeded_at: float | None = None
    checked_at: float | None = None
    state: str = "slow"
    detail: str = "not checked yet"
    task: asyncio.Task[None] | None = None

    @property
    def running(self) -> bool:
        return self.task is not None and not self.task.done()


class Readiness:
    """The state of all dependencies of a service.

    ``checks`` maps a name to a coroutine function that raises if the dependency does not work. A
    check must not queue for the capacity it judges: take a free connection at once or raise
    :class:`Saturated`, or use a connection of its own.

    A success counts as evidence for ``max_age`` seconds. A check gets ``timeout`` seconds, and
    its result is reused for ``pause`` seconds, so that many probes do not become many checks.

    The service is ready if every dependency is up or busy. A slow one is tolerated for ``grace``
    seconds after its last success: if all replicas withdrew because a shared dependency is slow,
    nobody would be left.

    Use it from one event loop; :meth:`saw` may be called from any thread.
    """

    def __init__(
        self,
        checks: Mapping[str, Callable[[], Awaitable[object]]],
        *,
        max_age: float = 10.0,
        timeout: float = 1.0,
        pause: float = 1.0,
        grace: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if max_age < 0 or timeout <= 0 or pause < 0 or grace < 0:
            raise ValueError("timeout must be positive, all other times not negative")
        self.max_age = max_age
        self.timeout = timeout
        self.pause = pause
        self.grace = grace
        self._clock = clock
        self._dependencies = {name: _Dependency(check) for name, check in checks.items()}

    def saw(self, name: str) -> None:
        """Report that a real use of the dependency has just succeeded. Costs next to nothing."""
        self._dependencies[name].succeeded_at = self._clock()

    async def report(self) -> ReadinessReport:
        """The state of everything, after at most ``timeout`` seconds. Never raises for a check."""
        unproven = [one for one in self._dependencies.values() if not self._fresh(one)]
        await asyncio.gather(*map(self._refresh, unproven))
        states = {name: self._describe(one) for name, one in self._dependencies.items()}
        return ReadinessReport(all(map(self._good_enough, states.values())), states)

    def _age(self, one: _Dependency) -> float | None:
        return None if one.succeeded_at is None else max(0.0, self._clock() - one.succeeded_at)

    def _fresh(self, one: _Dependency) -> bool:
        age = self._age(one)
        return age is not None and age <= self.max_age

    async def _refresh(self, one: _Dependency) -> None:
        if not one.running:
            if one.checked_at is not None and self._clock() - one.checked_at < self.pause:
                return
            one.task = asyncio.create_task(self._check(one))
        assert one.task is not None
        # Neither a cancelled probe nor a check that ignores its time limit can harm the others:
        # wait() leaves the shared task alone and returns in time.
        await asyncio.wait({one.task}, timeout=self.timeout)

    async def _check(self, one: _Dependency) -> None:
        state, detail = "slow", f"no answer within {self.timeout} s"
        try:
            async with asyncio.timeout(self.timeout):
                await one.check()
            state, detail = "up", ""
            one.succeeded_at = self._clock()
        except TimeoutError:
            pass
        except Saturated as error:
            state, detail = "busy", str(error)
        except Exception as error:
            state, detail = "unreachable", f"{type(error).__name__}: {error}"
        finally:
            one.state, one.detail, one.checked_at = state, detail, self._clock()

    def _describe(self, one: _Dependency) -> DependencyState:
        age = self._age(one)
        if self._fresh(one):
            return DependencyState("up", age, stale=False)
        if one.running:  # the check has not even ended yet
            return DependencyState("slow", age, True, f"no answer within {self.timeout} s")
        return DependencyState(one.state, age, True, one.detail)

    def _good_enough(self, one: DependencyState) -> bool:
        if one.state == "slow":
            return one.age is not None and one.age <= self.grace
        return one.state != "unreachable"
