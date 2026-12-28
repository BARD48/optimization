"""Split a stretch of time into named stages, and waiting from work, also when stages overlap.

One timer around a request says that it was slow. Timers around its parts say more, but parts that
run side by side add up to more than the whole, and a part that contains another counts it twice.
This clock keeps, per stage, the sum, the time during which at least one such span was open, and
the time not spent in inner stages. It counts as spans open and close and stores none of them.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass


@dataclass(frozen=True)
class StageTime:
    """Seconds of one stage, over its finished spans; ``elapsed`` includes the open ones.

    ``total`` adds up all spans, so three seconds side by side are three. ``elapsed`` counts a
    moment once, however many spans were open. ``exclusive`` leaves out the time in inner stages.
    """

    count: int
    total: float
    elapsed: float
    exclusive: float
    longest: float


@dataclass(frozen=True)
class StageReport:
    """The time since the clock was made: ``working + waiting + untracked == elapsed``.

    A moment belongs to ``working`` when any innermost open span works, to ``waiting`` when all of
    them wait, and to ``untracked`` when no span is open.
    """

    elapsed: float
    working: float
    waiting: float
    untracked: float
    stages: dict[str, StageTime]


class _Stage:
    __slots__ = ("active", "count", "elapsed", "exclusive", "longest", "since", "total")

    def __init__(self) -> None:
        self.count = self.active = 0
        self.total = self.elapsed = self.exclusive = self.longest = self.since = 0.0


class _Span:
    """One use of a stage: ``with clock.stage("parse"):``. It cannot be entered twice."""

    __slots__ = (
        "children",
        "inside",
        "name",
        "open",
        "outer",
        "owner",
        "parent",
        "since",
        "stage",
        "start",
        "waiting",
    )

    def __init__(self, owner: StageClock, name: str, waiting: bool) -> None:
        self.owner, self.name, self.waiting = owner, name, waiting
        self.outer: _Span | None = None
        self.parent: _Span | None = None
        self.stage: _Stage | None = None
        self.children, self.open = 0, False
        self.start = self.since = self.inside = 0.0

    def __enter__(self) -> None:
        if self.stage is not None:
            raise RuntimeError("a span can be used once; ask the clock for another one")
        self.outer = _innermost.get()
        self.owner._open(self)
        _innermost.set(self)

    def __exit__(self, *error: object) -> None:
        self.owner._close(self)
        if _innermost.get() is self:
            _innermost.set(self.outer)


#: The innermost span of this thread or task; a task starts with the one it was created in.
_innermost: ContextVar[_Span | None] = ContextVar("velopt_stage", default=None)


class StageClock:
    """Collects stage times from any number of threads and tasks.

    At most ``max_stages`` names are kept; later ones are added up as ``other``. ``clock`` counts
    seconds and must not go backwards.
    """

    def __init__(
        self, *, max_stages: int = 64, clock: Callable[[], float] = time.perf_counter
    ) -> None:
        if max_stages < 1:
            raise ValueError("max_stages must be at least 1")
        self._max_stages, self._clock = max_stages, clock
        self._lock = threading.Lock()
        self._stages: dict[str, _Stage] = {}
        #: Innermost open spans that work, and that wait.
        self._work = self._wait = 0
        self._working = self._waiting = self._untracked = 0.0
        self._began = self._last = clock()

    def stage(self, name: str, *, waiting: bool = False) -> _Span:
        """A context manager for one span. Pass ``waiting=True`` for a queue, a pool, a lock."""
        return _Span(self, name, waiting)

    def report(self) -> StageReport:
        with self._lock:
            now = self._move()
            stages = {
                name: StageTime(
                    s.count,
                    s.total,
                    s.elapsed + (now - s.since if s.active else 0.0),
                    s.exclusive,
                    s.longest,
                )
                for name, s in self._stages.items()
            }
            return StageReport(
                now - self._began, self._working, self._waiting, self._untracked, stages
            )

    def _move(self) -> float:
        """Give the time since the last event to what was going on, and return now."""
        now = self._clock()
        passed = now - self._last
        self._last = now
        if self._work:
            self._working += passed
        elif self._wait:
            self._waiting += passed
        else:
            self._untracked += passed
        return now

    def _innermost_changes(self, span: _Span, by: int) -> None:
        if span.waiting:
            self._wait += by
        else:
            self._work += by

    def _open(self, span: _Span) -> None:
        with self._lock:
            now = self._move()
            stage = self._stages.get(span.name)
            if stage is None:
                name = span.name if len(self._stages) < self._max_stages else "other"
                stage = self._stages.setdefault(name, _Stage())
            parent = span.outer
            while parent is not None and (parent.owner is not self or not parent.open):
                parent = parent.outer
            span.stage, span.parent, span.start, span.open = stage, parent, now, True
            if stage.active == 0:
                stage.since = now
            stage.active += 1
            self._innermost_changes(span, 1)
            if parent is not None:
                if parent.children == 0:
                    parent.since = now
                    self._innermost_changes(parent, -1)
                parent.children += 1

    def _close(self, span: _Span) -> None:
        with self._lock:
            now = self._move()
            stage, parent = span.stage, span.parent
            if stage is None or not span.open:
                return
            span.open = False
            if span.children:  # an inner task goes on after its outer span
                span.inside += now - span.since
            else:
                self._innermost_changes(span, -1)
            lasted = now - span.start
            stage.count += 1
            stage.total += lasted
            stage.exclusive += lasted - span.inside
            stage.longest = max(stage.longest, lasted)
            stage.active -= 1
            if stage.active == 0:
                stage.elapsed += now - stage.since
            if parent is not None and parent.open:
                parent.children -= 1
                if parent.children == 0:
                    parent.inside += now - parent.since
                    self._innermost_changes(parent, 1)
