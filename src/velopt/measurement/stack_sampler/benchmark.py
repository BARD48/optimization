"""A job whose expensive function nobody suspects: timers against a sampler."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.stack_sampler.baseline import SuspectTimers
from velopt.measurement.stack_sampler.optimized import StackSampler


def load(number: int) -> list[int]:
    return [(number * n) % 97 for n in range(200)]


def tidy(values: list[int]) -> int:
    """The expensive one: it does far more than its name says."""
    total = 0
    for _ in range(40):
        for value in values:
            total = (total * 31 + value) % 1_000_003
    return total


def save(store: list[int], value: int) -> None:
    store.append(value)


@dataclass(frozen=True)
class Seen:
    answer: tuple[int, ...]
    hottest: str
    named: bool


def _job(rounds: int, load: Callable[[int], list[int]], save: Callable[..., None]) -> list[int]:
    store: list[int] = []
    for number in range(rounds):
        save(store, tidy(load(number)))
    return store


def _timers(rounds: int) -> Seen:
    timers = SuspectTimers()
    store = _job(rounds, timers.timed(load), timers.timed(save))
    hottest = max(timers.seconds, key=timers.seconds.__getitem__)
    return Seen(tuple(store), hottest, hottest == "tidy")


def _sampler(rounds: int) -> Seen:
    with StackSampler(interval=0.002) as sampler:
        store = _job(rounds, load, save)
    functions = sampler.report().functions
    hottest = functions[0].name if functions else "nothing"
    return Seen(tuple(store), hottest, hottest == "tidy")


def _facts(seen: Seen) -> Mapping[str, float]:
    return {"expensive_function_named": float(seen.named)}


SUITE = Suite(
    technique="measurement.stack_sampler",
    variants=(Variant("timers on suspects", _timers), Variant("stack sampler", _sampler)),
    datasets={"small": lambda: 60, "medium": lambda: 400, "large": lambda: 900},
    equivalent=lambda a, b: a.answer == b.answer,
    observe=_facts,
    time_is_secondary=True,
    notes="expensive_function_named: 1 when the report's first entry is the costly function",
)
