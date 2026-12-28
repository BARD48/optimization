"""Look for an order of operations and faults that breaks a promise, and cut it down.

Tests written by hand check the cases that somebody thought of. The others need a delete after a
compaction and then a crash. So operations and faults are drawn at random, and after each of them
the invariants are checked: statements that must hold whatever has happened. The random numbers
come from a seed, so a failure can be repeated, and steps are left out as long as it stays.
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Generic, NamedTuple, TypeVar

S = TypeVar("S")

#: Does something to the system, with random numbers from the generator it is given.
Action = Callable[[S, random.Random], object]
#: Returns ``False`` or raises an exception if the promise is broken.
Invariant = Callable[[S], object]


class ChaosStep(NamedTuple):
    """An action by name, and the seed of its random numbers: the same step does the same."""

    name: str
    seed: int


@dataclass(frozen=True)
class ChaosFailure:
    """``run_chaos(..., seed=seed, runs=1)`` with the same arguments fails in the same way.

    ``broken`` names the invariant, or the action that raised. ``steps`` is the shortened
    sequence, ``found_with`` the length of the one that was found. If ``repeatable`` is false the
    same steps did not fail a second time: something in the system does not follow from them.
    """

    seed: int
    broken: str
    error: str
    steps: tuple[ChaosStep, ...]
    found_with: int
    repeatable: bool

    def __str__(self) -> str:
        path = ", ".join(step.name for step in self.steps)
        return f"{self.broken}: {self.error} after {path} (seed {self.seed})"


@dataclass(frozen=True)
class ChaosReport:
    """``failure`` is the first one found. ``complete``: no run was left out for lack of time."""

    failure: ChaosFailure | None
    runs: int
    steps: int
    complete: bool


class _TimeUp(Exception):
    pass


class _Broken(NamedTuple):
    length: int
    name: str
    error: str
    kind: type | None


def replay_steps(
    system: S, actions: Mapping[str, Action[S]], steps: Iterable[tuple[str, int]]
) -> None:
    """Do the steps of a failure to ``system``, for a test that keeps it from coming back."""
    for name, seed in steps:
        actions[name](system, random.Random(seed))


class _Player(Generic[S]):
    def __init__(
        self,
        make: Callable[[], S],
        actions: Mapping[str, Action[S]],
        invariants: Mapping[str, Invariant[S]],
        at_end: Mapping[str, Invariant[S]],
        close: Callable[[S], object],
        out_of_time: Callable[[], bool],
    ) -> None:
        self._make, self._actions, self._close = make, actions, close
        self._invariants, self._at_end, self._out_of_time = invariants, at_end, out_of_time
        self.done = 0

    def play(self, steps: Sequence[ChaosStep]) -> _Broken | None:
        system = self._make()
        try:
            for length, step in enumerate(steps, 1):
                if self._out_of_time():
                    raise _TimeUp
                self.done += 1
                try:
                    replay_steps(system, self._actions, [step])
                except Exception as error:
                    return _Broken(length, step.name, _text(error), type(error))
                broken = self._check(system, self._invariants, length)
                if broken:
                    return broken
            return self._check(system, self._at_end, len(steps))
        finally:
            self._close(system)

    @staticmethod
    def _check(system: S, invariants: Mapping[str, Invariant[S]], length: int) -> _Broken | None:
        for name, holds in invariants.items():
            try:
                if holds(system) is False:
                    return _Broken(length, name, "does not hold", None)
            except Exception as error:
                return _Broken(length, name, _text(error), type(error))
        return None


def _text(error: Exception) -> str:
    return f"{type(error).__name__}: {error}".rstrip(": ")


def run_chaos(
    make: Callable[[], S],
    operations: Mapping[str, Action[S]],
    faults: Mapping[str, Action[S]],
    invariants: Mapping[str, Invariant[S]],
    *,
    at_end: Mapping[str, Invariant[S]] | None = None,
    close: Callable[[S], object] = lambda system: None,
    fault_share: float = 0.2,
    seed: int = 0,
    runs: int = 100,
    steps: int = 50,
    max_seconds: float = 30.0,
    max_shrinks: int = 1000,
    clock: Callable[[], float] = time.monotonic,
) -> ChaosReport:
    """Play ``runs`` random sequences of ``steps`` steps, each on a new system from ``make``.

    Run number i uses the seed ``seed + i``. ``invariants`` are checked after each step,
    ``at_end`` once after the last one. An action that raises has failed too: errors that belong
    to normal use are caught inside the action. The first failure ends the search and is
    shortened by at most ``max_shrinks`` replays, each of which must break the same invariant.
    ``close`` is called for every system. After ``max_seconds`` no further step begins; a single
    action that hangs is not interrupted.
    """
    if not operations or not (invariants or at_end):
        raise ValueError("at least one operation and one invariant")
    if set(operations) & set(faults):
        raise ValueError("an operation and a fault have the same name")
    if runs < 1 or steps < 1 or max_shrinks < 0 or not max_seconds > 0:
        raise ValueError("runs, steps and max_seconds must be above 0, max_shrinks not below")
    if not 0 <= fault_share <= 1:
        raise ValueError("fault_share must be between 0 and 1")
    until = clock() + max_seconds
    actions = {**operations, **faults}
    player = _Player(make, actions, invariants, at_end or {}, close, lambda: clock() >= until)
    for number in range(runs):
        pick, sequence = random.Random(seed + number), []
        for _ in range(steps):
            names = faults if faults and pick.random() < fault_share else operations
            sequence.append(ChaosStep(pick.choice(list(names)), pick.getrandbits(32)))
        try:
            broken = player.play(sequence)
        except _TimeUp:
            return ChaosReport(None, number, player.done, complete=False)
        if broken:
            failure = _shorten(player, sequence, broken, seed + number, max_shrinks)
            return ChaosReport(failure, number + 1, player.done, complete=True)
    return ChaosReport(None, runs, player.done, complete=True)


def _shorten(
    player: _Player[S], sequence: list[ChaosStep], first: _Broken, seed: int, max_shrinks: int
) -> ChaosFailure:
    """Leave out halves, then quarters, and at last single steps, as long as it still fails."""
    best, broken = sequence[: first.length], first
    left = max_shrinks

    def fails(candidate: list[ChaosStep]) -> bool:
        nonlocal best, broken
        found = player.play(candidate)
        if found is None or (found.name, found.kind) != (first.name, first.kind):
            return False
        best, broken = candidate[: found.length], found
        return True

    repeatable = True
    try:
        repeatable = left == 0 or fails(best)
        left -= 1
        size = len(best) // 2 if repeatable else 0
        while size:
            start, shorter = 0, False
            while start < len(best) and left > 0:
                left -= 1
                if fails(best[:start] + best[start + size :]):
                    shorter = True  # what stands at ``start`` now is new: try the same place
                else:
                    start += size
            if left <= 0:
                break
            if size > 1 or not shorter:  # single steps are tried until none can go
                size //= 2
    except _TimeUp:
        pass  # the shortest one so far is good enough
    return ChaosFailure(seed, broken.name, broken.error, tuple(best), len(sequence), repeatable)
