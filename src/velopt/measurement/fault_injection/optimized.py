"""Break things on purpose, on a plan, and refuse to believe a test whose fault never happened.

A test that makes the third query fail passes just as well when there were only two queries. So a
plan writes down every effect it had, and leaving it raises :class:`PlanInvalid` when a planned
fault had none. The same seed breaks the same calls, whatever the threads do in between.
"""

from __future__ import annotations

import asyncio
import functools
import inspect
import random
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from types import ModuleType
from typing import Any

KINDS = ("error", "delay", "hang", "cut", "corrupt")


class PlanInvalid(AssertionError):
    """A planned fault had no effect, so the run proves nothing about it."""


class HangEnded(TimeoutError):
    """A planned hang came to its limit, or its plan ended first."""


@dataclass(frozen=True)
class Fault:
    """One planned fault at the point named ``point``.

    ``kind``: ``error`` raises ``error`` instead of calling; ``delay`` waits ``seconds`` first;
    ``hang`` waits until ``seconds`` have passed or the plan ends, then raises :class:`HangEnded`;
    ``cut`` returns the first part of the result, as large as ``keep`` says; ``corrupt`` returns
    a changed result, made by ``change`` if given. ``calls`` numbers the calls to hit, from 1;
    ``rate`` instead hits that share of the calls.
    """

    point: str
    kind: str
    calls: tuple[int, ...] = (1,)
    rate: float | None = None
    error: Callable[[], BaseException] = ConnectionError
    seconds: float = 0.0
    keep: float = 0.5
    change: Callable[[Any], Any] | None = None

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"kind must be one of {', '.join(KINDS)}, not {self.kind!r}")
        if self.rate is None and (not self.calls or min(self.calls) < 1):
            raise ValueError("calls must be numbers from 1 up")
        if self.rate is not None and not 0 < self.rate <= 1:
            raise ValueError("rate must be above 0 and at most 1")
        if self.kind in ("delay", "hang") and self.seconds <= 0:
            raise ValueError(f"a {self.kind} needs seconds, so that it ends")
        if not 0 <= self.keep < 1:
            raise ValueError("keep must be from 0 up to, not including, 1")


@dataclass(frozen=True)
class FaultEffect:
    """The proof: which fault changed which call, and how."""

    fault: Fault
    call: int
    what: str


def _wrong(value: Any, pick: random.Random) -> Any:
    """A value of the same type that is not equal, or the same value if there is no easy one."""
    if isinstance(value, bytes | str) and value:
        at = pick.randrange(len(value))
        if isinstance(value, bytes):
            return value[:at] + bytes((value[at] ^ 1 << pick.randrange(8),)) + value[at + 1 :]
        return value[:at] + ("?" if value[at] != "?" else "!") + value[at + 1 :]
    if isinstance(value, bool):
        return not value
    if isinstance(value, int | float):
        return value + 1
    return value


class FaultPlan:
    """A context manager: inside it, wrapped and patched functions misbehave as planned.

    On leaving, patches are undone and hanging calls released. If the block itself did not fail,
    :class:`PlanInvalid` is raised for faults without an effect. Safe for threads and tasks.
    """

    def __init__(
        self, *faults: Fault, seed: int = 0, sleep: Callable[[float], None] = time.sleep
    ) -> None:
        if not faults:
            raise ValueError("a plan needs at least one fault")
        self._faults, self._seed, self._sleep = faults, seed, sleep
        self._lock = threading.Lock()
        self._calls: dict[str, int] = {}
        self._effects: list[FaultEffect] = []
        self._undo: list[Callable[[], None]] = []
        self._over = threading.Event()
        self._entered = False

    @property
    def effects(self) -> tuple[FaultEffect, ...]:
        with self._lock:
            return tuple(self._effects)

    def without_effect(self) -> list[str]:
        """What :class:`PlanInvalid` would complain about at this moment."""
        with self._lock:
            proven = {id(effect.fault) for effect in self._effects}
            return [
                f"{fault.kind} at {fault.point!r} had no effect "
                f"(the point was called {self._calls.get(fault.point, 0)} times)"
                for fault in self._faults
                if id(fault) not in proven
            ]

    def wrap(self, point: str, function: Callable[..., Any]) -> Callable[..., Any]:
        """``function``, plain or ``async``, with the faults planned for ``point``."""
        if inspect.iscoroutinefunction(function):

            @functools.wraps(function)
            async def faulty_async(*args: Any, **kwargs: Any) -> Any:
                call, due = self._next_call(point)
                for fault in due:
                    if fault.kind in ("delay", "hang"):
                        self._prove(fault, call, f"waited up to {fault.seconds} s")
                        await asyncio.sleep(fault.seconds)
                    self._raise_if_due(fault, call)
                return self._spoil(due, call, await function(*args, **kwargs))

            return faulty_async

        @functools.wraps(function)
        def faulty(*args: Any, **kwargs: Any) -> Any:
            call, due = self._next_call(point)
            for fault in due:
                if fault.kind in ("delay", "hang"):
                    self._prove(fault, call, f"waited up to {fault.seconds} s")
                if fault.kind == "delay":
                    self._sleep(fault.seconds)
                elif fault.kind == "hang":
                    self._over.wait(fault.seconds)
                self._raise_if_due(fault, call)
            return self._spoil(due, call, function(*args, **kwargs))

        return faulty

    def patch(self, owner: Any, name: str, point: str | None = None) -> None:
        """Replace ``owner.name`` until the plan is left. The point is called ``name`` if unnamed.

        ``owner`` is a module, a class or an instance. Only inside of the ``with`` block.
        """
        if not self._entered:
            raise RuntimeError("patch inside of the plan's with block, or it is never undone")
        point = point or name
        own = vars(owner).get(name, self)
        found = getattr(owner, name)  # AttributeError for a name that does not exist
        replacement: Any
        if isinstance(owner, type) and not isinstance(owner, ModuleType):
            raw = inspect.getattr_static(owner, name)
            if isinstance(raw, staticmethod | classmethod):
                replacement = type(raw)(self.wrap(point, raw.__func__))
            else:
                replacement = self.wrap(point, raw)
        else:
            replacement = self.wrap(point, found)
        setattr(owner, name, replacement)
        if own is self:
            self._undo.append(lambda: delattr(owner, name))
        else:
            self._undo.append(lambda: setattr(owner, name, own))

    def __enter__(self) -> FaultPlan:
        if self._entered:
            raise RuntimeError("a plan is used once: its calls are counted from the beginning")
        self._entered = True
        return self

    def __exit__(self, kind: type[BaseException] | None, *error: object) -> None:
        self._over.set()
        while self._undo:
            self._undo.pop()()
        missing = self.without_effect()
        if kind is None and missing:
            raise PlanInvalid("; ".join(missing))

    def _next_call(self, point: str) -> tuple[int, list[Fault]]:
        with self._lock:
            call = self._calls[point] = self._calls.get(point, 0) + 1
        if self._over.is_set():
            return call, []
        return call, [
            fault
            for index, fault in enumerate(self._faults)
            if fault.point == point
            and (
                call in fault.calls
                if fault.rate is None
                else random.Random(f"{self._seed}/{index}/{call}").random() < fault.rate
            )
        ]

    def _prove(self, fault: Fault, call: int, what: str) -> None:
        with self._lock:
            self._effects.append(FaultEffect(fault, call, what))

    def _raise_if_due(self, fault: Fault, call: int) -> None:
        if fault.kind == "hang":
            raise HangEnded(f"planned hang at {fault.point!r}, call {call}")
        if fault.kind == "error":
            error = fault.error()
            self._prove(fault, call, f"raised {type(error).__name__}")
            raise error

    def _spoil(self, due: list[Fault], call: int, result: Any) -> Any:
        for fault in due:
            if fault.kind == "cut" and hasattr(result, "__len__") and len(result):
                shorter = result[: int(len(result) * fault.keep)]
                self._prove(fault, call, f"cut from {len(result)} to {len(shorter)}")
                result = shorter
            elif fault.kind == "corrupt":
                pick = random.Random(f"{self._seed}/{fault.point}/{call}")
                other = fault.change(result) if fault.change else _wrong(result, pick)
                if other != result:
                    self._prove(fault, call, f"changed {type(result).__name__}")
                    result = other
        return result
