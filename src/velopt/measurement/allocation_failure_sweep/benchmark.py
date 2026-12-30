"""Two tests against a sweep, over functions with and without a planted weakness."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import partial

from velopt.bench import Suite, Variant
from velopt.measurement.allocation_failure_sweep import baseline, optimized
from velopt.measurement.allocation_failure_sweep.optimized import FailingStep


class Handles:
    """Counts what is open, in place of real files."""

    def __init__(self) -> None:
        self.open = 0

    def acquire(self) -> None:
        self.open += 1

    def give_back(self) -> None:
        self.open -= 1


HANDLES = Handles()
Built = tuple[list[int], int]
Builder = Callable[[int, FailingStep], Built]


def _fast(count: int, step: FailingStep) -> list[int]:
    return [step(int.__mul__, number, number) for number in range(count)]


def _slow(count: int) -> list[int]:
    return [number * number for number in range(count)]


def sound(count: int, step: FailingStep) -> Built:
    """Everything up to the finished result is inside the guard."""
    HANDLES.acquire()
    try:
        squares = _fast(count, step)
        return step(list, squares), step(sum, squares)
    except MemoryError:
        squares = _slow(count)
        return squares, sum(squares)
    finally:
        HANDLES.give_back()


def computation_guarded(count: int, step: FailingStep) -> Built:
    """The guard ends before the result is put together."""
    try:
        squares = _fast(count, step)
    except MemoryError:
        squares = _slow(count)
    return step(list, squares), step(sum, squares)


def leaks_late(count: int, step: FailingStep) -> Built:
    """Falls back correctly, but a late failure skips the end of the handle."""
    try:
        squares = _fast(count, step)
        HANDLES.acquire()
        result = step(list, squares), step(sum, squares)
        HANDLES.give_back()
        return result
    except MemoryError:
        squares = _slow(count)
        return squares, sum(squares)


def keeps_half(count: int, step: FailingStep) -> Built:
    """Goes on with what it has when a later part fails."""
    squares: list[int] = []
    try:
        squares = _fast(count, step)
        return step(list, squares), step(sum, squares)
    except MemoryError:
        return (squares, 0) if squares else (_slow(count), sum(_slow(count)))


BUILDERS: Mapping[str, Builder] = {
    "sound": sound,
    "computation_guarded": computation_guarded,
    "leaks_late": leaks_late,
    "keeps_half": keeps_half,
}


@dataclass(frozen=True)
class Found:
    problems: Mapping[str, Sequence[str]]


def _two_tests(count: int) -> Found:
    return Found(
        {name: baseline.two_tests(partial(build, count)) for name, build in BUILDERS.items()}
    )


def _sweep(count: int) -> Found:
    problems = {}
    for name, build in BUILDERS.items():
        report = optimized.sweep_failures(partial(build, count), gauge=lambda: HANDLES.open)
        problems[name] = report.problems
        HANDLES.open = 0  # the planted leaks
    return Found(problems)


def _facts(found: Found) -> Mapping[str, float]:
    weak = [name for name in found.problems if name != "sound"]
    return {"weak_found": sum(bool(found.problems[name]) for name in weak), "of": len(weak)}


SUITE = Suite(
    technique="measurement.allocation_failure_sweep",
    variants=(Variant("two tests", _two_tests), Variant("sweep", _sweep)),
    datasets={"small": lambda: 30, "medium": lambda: 100, "large": lambda: 400},
    equivalent=lambda a, b: not a.problems["sound"] and not b.problems["sound"],
    observe=_facts,
    time_is_secondary=True,
    notes="weak_found: functions with a planted weakness that were found out; a sweep runs the "
    "function once for each step",
)
