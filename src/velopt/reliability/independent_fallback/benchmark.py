"""Calls while one shared account is used up: requests sent and seconds paused."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.reliability.independent_fallback import Target, call_with_fallbacks
from velopt.reliability.independent_fallback.baseline import call_in_order


@dataclass(frozen=True)
class Outcome:
    answered_by: list[str]
    sends: int
    seconds_paused: float


class _Refused(ConnectionError):
    resource = "account:first"


TARGETS = [
    *(Target(f"model-{n}@first", frozenset({"account:first"})) for n in range(3)),
    Target("model@second", frozenset({"account:second"})),
]


def _run(call: Callable[..., str]) -> Callable[[int], Outcome]:
    def run(calls: int) -> Outcome:
        sends = 0
        paused: list[float] = []

        def send(target: Target) -> str:
            nonlocal sends
            sends += 1
            if "account:first" in target.uses:
                raise _Refused
            return target.name

        answers = [call(TARGETS, send, sleep=paused.append) for _ in range(calls)]
        return Outcome(answers, sends, sum(paused))

    return run


def _independent(*args: object, **options: object) -> str:
    return call_with_fallbacks(*args, used_up=lambda e: e.resource, **options)  # type: ignore


SUITE = Suite(
    technique="reliability.independent_fallback",
    variants=(
        Variant("next in the list", _run(call_in_order)),
        Variant("independent", _run(_independent)),
    ),
    datasets={"small": lambda: 100, "medium": lambda: 1_000, "large": lambda: 10_000},
    equivalent=lambda expected, result: expected.answered_by == result.answered_by,
    observe=lambda o: {"sends": o.sends, "seconds_paused": o.seconds_paused},
    time_is_secondary=True,
    notes="pauses are counted, not slept; every send would be a round trip",
)
