"""The first request of a fresh process, with and without a warm-up."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.reliability.warmup_before_ready import Warmup
from velopt.reliability.warmup_before_ready.baseline import ReadyAtOnce


@dataclass(frozen=True)
class Outcome:
    answers: list[int]
    built_during_first_request: int
    built_before_ready: int


def _run(make: Callable[[Callable[[], object]], Warmup | ReadyAtOnce]) -> Callable[[int], Outcome]:
    def run(entries: int) -> Outcome:
        table: dict[int, int] = {}

        def request(number: int) -> int:
            if not table:  # the lazy initialisation that somebody has to pay for
                table.update((n, n * n % 9973) for n in range(entries))
            return table[number]

        warmup = make(lambda: request(0))
        assert warmup.wait().ready
        before = len(table)
        answers = [request(number) for number in (1, 2, 3)]
        return Outcome(answers, len(table) - before, before)

    return run


SUITE = Suite(
    technique="reliability.warmup_before_ready",
    variants=(
        Variant("ready at once", _run(ReadyAtOnce)),
        Variant("warm up first", _run(Warmup)),
    ),
    datasets={"small": lambda: 20_000, "medium": lambda: 100_000, "large": lambda: 500_000},
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda o: {
        "entries_built_in_first_request": o.built_during_first_request,
        "entries_built_before_ready": o.built_before_ready,
    },
    time_is_secondary=True,
    notes="the total work is the same; it moves from the first request to the start",
)
