"""Time every call as a whole, and look into only one in n.

Where the time of a call goes hardly changes from one call to the next, so a sample shows it. How
often and how long is worth knowing for all calls, and costs two readings of the clock. In a call
that is not in the sample a phase does nothing: one look at a context variable.
"""

from __future__ import annotations

import contextlib
import random
import threading
import time
from collections.abc import Callable
from contextlib import AbstractContextManager
from contextvars import ContextVar
from dataclasses import dataclass


@dataclass(frozen=True)
class PhaseShare:
    """One phase, judged by the sample. Time in inner phases belongs to those.

    ``share`` is its part of the sampled calls' time. ``estimated_total`` applies that share to
    the time of all calls. ``per_call`` is how often a call goes through it.
    """

    share: float
    estimated_total: float
    per_call: float


@dataclass(frozen=True)
class CallReport:
    """All calls of one name. Seconds; ``sampled`` says on how many calls ``phases`` rests."""

    calls: int
    errors: int
    total: float
    longest: float
    sampled: int
    phases: dict[str, PhaseShare]

    @property
    def unexplained(self) -> float | None:
        """The share of time outside all phases, or ``None`` if no call was sampled."""
        if not self.sampled:
            return None
        return max(0.0, 1.0 - sum(phase.share for phase in self.phases.values()))


class _Stats:
    def __init__(self) -> None:
        self.started = self.calls = self.errors = self.sampled = 0
        self.total = self.longest = self.sampled_total = 0.0
        self.phases: dict[str, tuple[int, float]] = {}


class PhaseSampler:
    """Collects the calls of a program. Safe for threads and tasks.

    By default the first call of each name is detailed, and then each ``every``-th one. With a
    ``seed`` each call is chosen at random with that chance, which is safer when calls come in a
    regular pattern. Exceptions pass through; the time until then is counted.
    """

    def __init__(
        self,
        every: int = 100,
        *,
        seed: int | None = None,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        if every < 1:
            raise ValueError("every must be at least 1")
        self._every, self._clock = every, clock
        self._random = None if seed is None else random.Random(seed)
        self._lock = threading.Lock()
        self._stats: dict[str, _Stats] = {}

    def call(self, name: str) -> _Call:
        """``with sampler.call("search") as call:``. ``call.detailed`` tells if it is sampled."""
        return _Call(self, name)

    def phase(self, name: str) -> AbstractContextManager[object]:
        """``with sampler.phase("parse"):`` anywhere inside a call, also in functions it calls."""
        outer = _current.get()
        if outer is None or outer.call.sampler is not self:
            return _NOTHING
        return _Phase(outer, name, self._clock)

    def report(self) -> dict[str, CallReport]:
        """Finished calls by name."""
        with self._lock:
            return {name: _summary(stats) for name, stats in self._stats.items() if stats.calls}

    def _begin(self, name: str) -> tuple[_Stats, bool]:
        with self._lock:
            stats = self._stats.setdefault(name, _Stats())
            if self._random is not None:
                chosen = self._random.random() * self._every < 1
            else:
                chosen = stats.started % self._every == 0
            stats.started += 1
            return stats, chosen


def _summary(stats: _Stats) -> CallReport:
    scale = stats.total / stats.sampled_total if stats.sampled_total else 0.0
    phases = {
        name: PhaseShare(
            share=seconds / stats.sampled_total if stats.sampled_total else 0.0,
            estimated_total=seconds * scale,
            per_call=count / stats.sampled,
        )
        for name, (count, seconds) in stats.phases.items()
    }
    return CallReport(stats.calls, stats.errors, stats.total, stats.longest, stats.sampled, phases)


class _Call:
    """One use of :meth:`PhaseSampler.call`. It cannot be entered twice."""

    __slots__ = ("_before", "_start", "_stats", "detailed", "found", "inner", "name", "sampler")

    def __init__(self, sampler: PhaseSampler, name: str) -> None:
        self.sampler, self.name = sampler, name
        self.detailed = False
        self.inner = 0.0
        self.found: dict[str, tuple[int, float]] | None = None
        self._stats: _Stats | None = None

    @property
    def call(self) -> _Call:
        """Itself, so that a call and a phase can both be the outer one."""
        return self

    def __enter__(self) -> _Call:
        if self._stats is not None:
            raise RuntimeError("a call can be entered once; ask the sampler for another one")
        self._stats, self.detailed = self.sampler._begin(self.name)
        self._before = _current.get()
        if self.detailed:
            self.found = {}
            _current.set(self)
        elif self._before is not None:
            _current.set(None)  # its phases must not count for the call around it
        self._start = self.sampler._clock()
        return self

    def __exit__(self, kind: type[BaseException] | None, *rest: object) -> None:
        seconds = self.sampler._clock() - self._start
        if self.detailed or self._before is not None:
            _current.set(self._before)
        stats = self._stats
        assert stats is not None
        with self.sampler._lock:
            stats.calls += 1
            stats.errors += kind is not None
            stats.total += seconds
            stats.longest = max(stats.longest, seconds)
            found, self.found = self.found, None  # a phase that ends later is not counted
            if found is not None:
                stats.sampled += 1
                stats.sampled_total += seconds
                for name, (count, spent) in found.items():
                    before = stats.phases.get(name, (0, 0.0))
                    stats.phases[name] = (before[0] + count, before[1] + spent)


class _Phase:
    """A phase of a sampled call."""

    __slots__ = ("_before", "_clock", "_name", "_outer", "_start", "call", "inner")

    def __init__(self, outer: _Call | _Phase, name: str, clock: Callable[[], float]) -> None:
        self.call: _Call = outer.call
        self.inner = 0.0
        self._outer, self._name, self._clock = outer, name, clock

    def __enter__(self) -> None:
        self._before = _current.get()
        _current.set(self)
        self.inner = 0.0
        self._start = self._clock()

    def __exit__(self, *error: object) -> None:
        seconds = self._clock() - self._start
        _current.set(self._before)
        with self.call.sampler._lock:
            self._outer.inner += seconds
            found = self.call.found
            if found is not None:
                count, spent = found.get(self._name, (0, 0.0))
                found[self._name] = (count + 1, spent + max(0.0, seconds - self.inner))


#: The innermost sampled call or phase of this thread or task, ``None`` in calls without detail.
_current: ContextVar[_Call | _Phase | None] = ContextVar("sampled_phase", default=None)
_NOTHING: AbstractContextManager[object] = contextlib.nullcontext()
