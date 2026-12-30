"""A test tool: make the first step of a function fail, then the second, until it runs through.

A guard around the computation looks complete, and the test that lets the computation fail passes.
Then memory runs out two lines later, where the result is put together, and the error escapes with
a file still open. Nobody writes a test for each such line. This tool does it: the function takes
a hook through which it makes its steps, and the hook lets the n-th one fail.
"""

from __future__ import annotations

import gc
import operator
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Generic, Literal, TypeVar

R = TypeVar("R")


class SweepIncomplete(RuntimeError):
    """The function made more steps than ``max_steps``, so the later ones were not tried."""


class FailingStep:
    """The hook. ``step(make, *args)`` returns ``make(*args)``, and ``step()`` only counts.

    In the call number ``fail_at`` it raises instead, once. Later calls work again, so a fallback
    can go through the same hook.
    """

    def __init__(self, fail_at: int | None, error: Callable[[], BaseException]) -> None:
        self._fail_at, self._error = fail_at, error
        self._lock = threading.Lock()
        self.calls = 0
        self.raised: BaseException | None = None

    def __call__(self, make: Callable[..., R] | None = None, *args: Any, **kwargs: Any) -> Any:
        with self._lock:
            self.calls += 1
            if self.calls == self._fail_at:
                self.raised = self._error()
                raise self.raised
        return None if make is None else make(*args, **kwargs)


@dataclass(frozen=True)
class StepOutcome:
    """How the function ended when step number ``step`` failed. Only the first two are good.

    ``leaked`` is by how much the gauge was higher afterwards than before.
    """

    step: int
    ended: Literal["fallback", "clean error", "error escaped", "wrong result"]
    detail: str
    leaked: int = 0

    @property
    def problem(self) -> str | None:
        found: list[str] = [] if self.ended in ("fallback", "clean error") else [self.ended]
        if self.leaked > 0:
            found.append(f"{self.leaked} leaked")
        return f"step {self.step}: {', '.join(found)} ({self.detail})" if found else None


@dataclass(frozen=True)
class SweepReport(Generic[R]):
    """``value`` is what the function returned without a fault. It has been released already."""

    value: R
    outcomes: tuple[StepOutcome, ...]

    @property
    def problems(self) -> tuple[str, ...]:
        """One line for each step whose failure did harm. A test asserts that there is none."""
        return tuple(outcome.problem for outcome in self.outcomes if outcome.problem)


def sweep_failures(
    function: Callable[[FailingStep], R],
    *,
    error: Callable[[], BaseException] = MemoryError,
    clean: tuple[type[BaseException], ...] = (),
    accept: Callable[[R], bool] | None = None,
    gauge: Callable[[], int] = lambda: 0,
    release: Callable[[R], object] = lambda result: None,
    max_steps: int = 1000,
) -> SweepReport[R]:
    """Run ``function(step)`` once without a fault, and then once for each step that can fail.

    A run is good when it returns a result that ``accept`` takes (by default one equal to that of
    the first run), or raises one of the ``clean`` errors, which are the ones it documents. The
    injected error itself is no clean error unless it is listed. ``gauge`` tells how many handles,
    slots or bytes are in use; it must be as low after each run as before, once ``release`` has
    been called with the result.

    An error of a run without a fault is raised: the function does not work at all. ``ValueError``
    if it never uses the hook, :class:`SweepIncomplete` if it makes more than ``max_steps`` steps.
    """
    if max_steps < 1:
        raise ValueError("max_steps must be at least 1")
    first = FailingStep(None, error)
    expected = function(first)
    if not first.calls:
        raise ValueError("the function made no step through its hook, so nothing can fail")
    good = accept or (lambda result: bool(operator.eq(result, expected)))
    if not good(expected):
        raise ValueError(f"the result without a fault is not accepted: {expected!r}")
    release(expected)
    gc.collect()  # what hangs in a reference cycle is late, not lost
    level = gauge()

    outcomes: list[StepOutcome] = []
    for number in range(1, max_steps + 1):
        step = FailingStep(number, error)
        ended, detail = _run(function, step, clean, good, release)
        failed, step.raised = step.raised is not None, None  # its traceback keeps frames alive
        before, level = level, gauge()
        if level > before:
            gc.collect()
            level = gauge()
        if not failed:  # fewer steps than this: all of them have failed once
            if level > before:
                raise ValueError("the function leaks without any fault")
            return SweepReport(expected, tuple(outcomes))
        outcomes.append(StepOutcome(number, ended, detail, max(0, level - before)))
    raise SweepIncomplete(f"more than {max_steps} steps")


def _run(
    function: Callable[[FailingStep], R],
    step: FailingStep,
    clean: tuple[type[BaseException], ...],
    good: Callable[[R], bool],
    release: Callable[[R], object],
) -> tuple[Literal["fallback", "clean error", "error escaped", "wrong result"], str]:
    try:
        result = function(step)
    except BaseException as caught:
        if step.raised is None:
            raise
        detail = f"{type(caught).__name__}: {caught}".rstrip(": ")
        if isinstance(caught, clean):
            return "clean error", detail
        if caught is step.raised or isinstance(caught, Exception):
            return "error escaped", detail
        raise  # an interrupt from outside
    try:
        return ("fallback" if good(result) else "wrong result"), f"returned {result!r:.80}"
    finally:
        release(result)
